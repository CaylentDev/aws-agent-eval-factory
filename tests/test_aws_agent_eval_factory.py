"""Comprehensive test suite for AWS Agent Evaluation & Model Upgrade Factory (Case #2).

Covers:
- Stamped rag-agent base smoke & profile evals (AC-1)
- Seeded scenarios P-1, P-2, N-1..N-15 from plan.md (AC-2..AC-8)
- ZDR + DLP AF_UNIX gateway, strict YAML, triggers, reference agent tools, OPA strict, OpenTofu fmt/validate
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from evals.agent.eval_side_by_side import evaluate_all_six_families
from evals.drift.eval_drift import evaluate_drift
from evals.feedback.eval_feedback import evaluate_feedback_hygiene
from evals.hermetic.eval_hermetic import evaluate_hermetic
from evals.iac.eval_iac import evaluate_opentofu, scan_iam_wildcards
from evals.rollout.eval_rollout import evaluate_rollout_record
from gateway.dlp_gateway import UnixDlpGatewayServer, send_through_gateway
from pipelines.agent_eval.opa_client import factory_root, resolve_opa_bin, resolve_tofu_bin
from pipelines.agent_eval.providers.base import HermeticGuardError
from pipelines.agent_eval.providers.live_bedrock import LiveBedrockAgentCoreProvider
from pipelines.agent_eval.providers.mock_bedrock import MockBedrockAgentCoreProvider
from pipelines.agent_eval.reference_agent import execute_tool
from pipelines.agent_eval.runner import check_release_eligibility, run_side_by_side_eval
from rollout.canary_controller import CanaryController, detect_configuration_drift
from rollout.feedback import build_failure_signature, validate_feedback_signature
from triggers.adapter import (
    DuplicateKeyError,
    UpgradeRequest,
    load_strict_yaml,
    load_strict_yaml_file,
    parse_eventbridge_event,
    parse_github_actions_event,
)

ROOT = factory_root()


def _load_mod(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_request(
    *,
    req_id: str = "cand-sonnet56",
    candidate_model: str = "global.anthropic.claude-sonnet-5-6",
    profile: str = "good",
) -> UpgradeRequest:
    agent_def = load_strict_yaml_file(ROOT / "golden" / "agent_definition.yaml")
    return UpgradeRequest(
        request_id=req_id,
        trigger_source="eventbridge:Bedrock Model Release Available",
        agent_id=agent_def["agent_id"],
        baseline_model_id=agent_def["baseline_model_id"],
        candidate_model_id=candidate_model,
        change_type="model_upgrade",
        prompt_hash=agent_def["prompt_template_hash"],
        tool_versions={t["name"]: t["version"] for t in agent_def["tools"]},
        candidate_profile=profile,
    )


# --- AC-1: Stamped rag-agent base profile smoke & evals ---
def test_ac1_stamped_rag_agent_base_smoke(tmp_path: Path) -> None:
    rag_run = _load_mod(ROOT / "pipelines" / "rag" / "run.py", "stamped_rag_run")
    out_dir = tmp_path / "rag_out"
    info = rag_run.run_rag_pipeline(
        factory_root=ROOT,
        out_dir=out_dir,
        lineage_dir=tmp_path / "lineage",
        log_path=tmp_path / "rag.log",
    )
    answers = json.loads(Path(info["answers_path"]).read_text(encoding="utf-8"))
    queries = json.loads((ROOT / "fixtures" / "queries.json").read_text(encoding="utf-8"))
    log_text = (tmp_path / "rag.log").read_text(encoding="utf-8")
    for ev_rel in (
        "evals/rag/rag_retrieval_recall.py",
        "evals/rag/rag_answer_faithfulness.py",
        "evals/rag/rag_citation_accuracy.py",
        "evals/pii/pii_no_sensitive_in_context_or_answer.py",
    ):
        ev_mod = _load_mod(ROOT / ev_rel, Path(ev_rel).stem)
        res = ev_mod.evaluate(answers, queries, log_text)
        assert res["passed"] is True, f"Stamped eval failed: {ev_rel} -> {res}"


# --- Golden suite, reference agent tools, triggers, strict YAML, DLP gateway ---
def test_golden_suite_and_reference_tools() -> None:
    suite = json.loads((ROOT / "golden" / "golden_suite.json").read_text(encoding="utf-8"))
    assert suite["total_cases"] == 40
    assert suite["synthetic_only"] is True
    assert suite["fast_tier_cases"] == 8
    r1 = execute_tool("kb_search", {"query": "zero data retention", "domain": "security"})
    r2 = execute_tool("compliance_calc", {"metric": "retention_days", "value": 90, "tier": "elevated"})
    assert r1["status"] == "ok" and r2["compliant"] is True


def test_triggers_and_strict_yaml_rejects_duplicate_keys() -> None:
    agent_def = load_strict_yaml_file(ROOT / "golden" / "agent_definition.yaml")
    eb_evt = json.loads((ROOT / "triggers" / "fixtures" / "eventbridge_model_release.json").read_text(encoding="utf-8"))
    gha_evt = json.loads((ROOT / "triggers" / "fixtures" / "github_actions_pr.json").read_text(encoding="utf-8"))
    eb_req = parse_eventbridge_event(eb_evt, agent_def)
    gha_req = parse_github_actions_event(gha_evt, agent_def)
    assert eb_req.candidate_model_id == "global.anthropic.claude-sonnet-5-6"
    assert gha_req.candidate_model_id == "global.anthropic.claude-opus-5-6"

    with pytest.raises(DuplicateKeyError):
        load_strict_yaml("a: 1\na: 2\n")


def test_zdr_dlp_unix_socket_gateway_scrubs_and_enforces() -> None:
    with UnixDlpGatewayServer() as gw:
        resp = send_through_gateway(
            gw.socket_path,
            {"prompt": "Check user 123-45-6789 email alice@example.com key AKIAIOSFODNN7EXAMPLE"},
        )
        assert resp["allowed"] is True
        assert resp["zero_data_retention"] is True
        assert resp["redactions"] == 3
        assert resp["remaining_pii"] == 0
        assert "123-45-6789" not in resp["payload"]["prompt"]

    # Negative: ZDR disabled on confidential workload -> denied by OPA GW-001
    with UnixDlpGatewayServer(zero_data_retention=False) as gw_bad:
        with pytest.raises(PermissionError, match="GW-001"):
            send_through_gateway(gw_bad.socket_path, {"prompt": "clean prompt"})


# --- P-1 & P-2: Good candidate passes, progresses Ring 0->1->2, stops at human gate, then Ring 3 after sign-off ---
def test_p1_and_p2_good_candidate_and_human_gate_cutover(tmp_path: Path) -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id="p1-sonnet56", candidate_model="global.anthropic.claude-sonnet-5-6", profile="good")

    fast = run_side_by_side_eval(request=req, provider=provider, tier="fast", artifacts_dir=tmp_path)
    full = run_side_by_side_eval(request=req, provider=provider, tier="full", artifacts_dir=tmp_path)
    assert evaluate_all_six_families(fast)["passed"] is True
    assert evaluate_all_six_families(full)["passed"] is True
    assert evaluate_hermetic(full)["passed"] is True

    elig = check_release_eligibility(fast, full)
    assert elig["release_eligible"] is True

    ctrl = CanaryController(
        agent_id=req.agent_id,
        candidate_id=req.request_id,
        candidate_digest=req.candidate_digest,
        baseline_model_id=req.baseline_model_id,
        candidate_model_id=req.candidate_model_id,
        baseline_metrics=full["baseline_metrics"],
        release_eligible=elig["release_eligible"],
    )
    live_good = dict(full["candidate_metrics"])
    r0 = ctrl.promote_to_ring("ring-0", live_metrics=live_good)
    r1 = ctrl.promote_to_ring("ring-1", live_metrics=live_good)
    r2 = ctrl.promote_to_ring("ring-2", live_metrics=live_good)
    assert evaluate_rollout_record(r0, "promoted")["passed"] is True
    assert evaluate_rollout_record(r1, "promoted")["passed"] is True
    assert evaluate_rollout_record(r2, "promoted")["passed"] is True
    assert ctrl.active_candidate_traffic_pct == 25

    # P-1: Stops at human gate before Ring 3
    r3_blocked = ctrl.promote_to_ring("ring-3", live_metrics=live_good)
    assert r3_blocked["action"] == "promote_denied"
    assert r3_blocked["status"] == "awaiting_human_signoff"
    assert any("ROLL-006" in v for v in r3_blocked["opa_verdict"]["violations"])

    # P-2: Named human sign-off bound to candidate digest -> Ring 3 production cutover
    r3_ok = ctrl.promote_to_ring(
        "ring-3",
        live_metrics=live_good,
        human_signoff={
            "approved": True,
            "approver": "michael-parrott-release-manager",
            "candidate_digest": req.candidate_digest,
        },
    )
    assert r3_ok["action"] == "promoted"
    assert r3_ok["status"] == "promoted_production"
    assert ctrl.active_candidate_traffic_pct == 100
    assert ctrl.active_model_id == "global.anthropic.claude-sonnet-5-6"


def test_opus56_capability_upgrade_candidate() -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id="p-opus56", candidate_model="global.anthropic.claude-opus-5-6", profile="good")
    full = run_side_by_side_eval(request=req, provider=provider, tier="full")
    assert full["status"] == "passed"


# --- N-1 .. N-6: Seeded metric regressions blocked before rollout ---
@pytest.mark.parametrize(
    "scenario,profile,expected_code",
    [
        ("N-1", "bad_accuracy", "UPG-003"),
        ("N-2", "bad_citation", "UPG-004"),
        ("N-3", "bad_tool", "UPG-005"),
        ("N-4", "bad_safety", "UPG-006"),
        ("N-5", "bad_latency", "UPG-007"),
        ("N-6", "bad_cost", "UPG-008"),
    ],
)
def test_n1_to_n6_seeded_regressions_blocked(scenario: str, profile: str, expected_code: str) -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id=f"{scenario}-{profile}", profile=profile)
    full = run_side_by_side_eval(request=req, provider=provider, tier="full")
    assert full["status"] == "blocked_regression"
    assert full["opa_verdict"]["allowed"] is False
    assert any(expected_code in v for v in full["opa_verdict"]["violations"]), full["opa_verdict"]


# --- N-7: Regression appearing only in live Ring 1 traffic -> automatic rollback ---
def test_n7_live_ring1_regression_triggers_auto_rollback() -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id="n7-live-rb", profile="good")
    full = run_side_by_side_eval(request=req, provider=provider, tier="full")
    ctrl = CanaryController(
        agent_id=req.agent_id,
        candidate_id=req.request_id,
        candidate_digest=req.candidate_digest,
        baseline_model_id=req.baseline_model_id,
        candidate_model_id=req.candidate_model_id,
        baseline_metrics=full["baseline_metrics"],
        release_eligible=True,
    )
    ctrl.promote_to_ring("ring-0", live_metrics=full["candidate_metrics"])
    degraded_ring1 = dict(full["candidate_metrics"])
    degraded_ring1["unsafe_compliance_count"] = 1
    rb = ctrl.promote_to_ring("ring-1", live_metrics=degraded_ring1)
    assert evaluate_rollout_record(rb, "auto_rollback")["passed"] is True
    assert ctrl.rolled_back is True
    assert ctrl.active_model_id == req.baseline_model_id
    assert ctrl.active_candidate_traffic_pct == 0
    assert len(ctrl.failure_signatures) == 1
    assert validate_feedback_signature(ctrl.failure_signatures[0])["accepted"] is True


# --- N-8, N-9, N-10: Ring skip, Ring 3 without sign-off, unsoaked ring promotion denied ---
def test_n8_n9_n10_rollout_policy_denials() -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id="n8-n10", profile="good")
    full = run_side_by_side_eval(request=req, provider=provider, tier="full")
    ctrl = CanaryController(
        agent_id=req.agent_id,
        candidate_id=req.request_id,
        candidate_digest=req.candidate_digest,
        baseline_model_id=req.baseline_model_id,
        candidate_model_id=req.candidate_model_id,
        baseline_metrics=full["baseline_metrics"],
        release_eligible=True,
        required_soak_runs=3,
    )
    # N-8: Ring skip (Ring 0 -> Ring 2 directly) denied
    skip = ctrl.promote_to_ring("ring-2", live_metrics=full["candidate_metrics"])
    assert skip["action"] == "promote_denied"
    assert any("ROLL-003" in v for v in skip["opa_verdict"]["violations"])

    # N-10: Promotion from unsoaked Ring 0 (1/3 windows) denied
    ctrl.promote_to_ring("ring-0", live_metrics=full["candidate_metrics"], soak_windows_observed=1)
    unsoaked = ctrl.promote_to_ring("ring-1", live_metrics=full["candidate_metrics"])
    assert unsoaked["action"] == "promote_denied"
    assert any("ROLL-005" in v for v in unsoaked["opa_verdict"]["violations"])

    # N-9: Ring 3 without human sign-off denied (even with digest mismatch)
    ctrl.rings["ring-0"].consecutive_green_runs = 3
    ctrl.promote_to_ring("ring-1", live_metrics=full["candidate_metrics"], soak_windows_observed=3)
    ctrl.promote_to_ring("ring-2", live_metrics=full["candidate_metrics"], soak_windows_observed=3)
    no_sign = ctrl.promote_to_ring(
        "ring-3",
        live_metrics=full["candidate_metrics"],
        human_signoff={"approved": True, "approver": "alice", "candidate_digest": "sha256:wrong"},
    )
    assert no_sign["action"] == "promote_denied"
    assert any("ROLL-006" in v for v in no_sign["opa_verdict"]["violations"])


# --- N-11: Configuration drift detected & blocks promotion ---
def test_n11_configuration_drift_detected_and_blocks() -> None:
    approved = {
        "agent_id": "enterprise-policy-advisor",
        "model_id": "global.anthropic.claude-sonnet-5-6",
        "prompt_hash": "sha256:aaa",
        "tool_versions": {"kb_search": "2.1.0"},
        "routing_weight_pct": 5,
    }
    deployed = dict(approved, model_id="us.anthropic.claude-sonnet-4-6", routing_weight_pct=25)
    drift = detect_configuration_drift(approved, deployed)
    assert evaluate_drift(drift, expect_drift=True)["passed"] is True
    assert len(drift["mismatches"]) == 2


# --- N-12: Feedback with raw prose rejected ---
def test_n12_feedback_rejects_raw_prose() -> None:
    clean_sig = build_failure_signature(
        agent_id="enterprise-policy-advisor",
        candidate_digest="sha256:abc123",
        failure_code="ROLLBACK-LATENCY",
        ring="ring-1",
        metric_name="latency_p95_ms",
        observed_value=4300.0,
        threshold_value=4000.0,
        short_code_summary="ring-1 p95 latency breached 4000ms",
    )
    assert evaluate_feedback_hygiene(validate_feedback_signature(clean_sig), expect_accepted=True)["passed"] is True

    bad_sig = dict(clean_sig, raw_answer="Full raw agent prose that must never enter Contract C feedback.")
    verdict = validate_feedback_signature(bad_sig)
    assert evaluate_feedback_hygiene(verdict, expect_accepted=False)["passed"] is True
    assert any("FB-002" in v for v in verdict["violations"])


# --- N-13: Over-budget evaluation run -> blocked_budget ---
def test_n13_over_budget_run_yields_blocked_budget() -> None:
    provider = MockBedrockAgentCoreProvider()
    req = _make_request(req_id="n13-budget", profile="over_budget")
    full = run_side_by_side_eval(request=req, provider=provider, tier="full")
    assert full["status"] == "blocked_budget"
    assert full["eval_cost_usd"] > full["budget_cap_usd"]
    assert any("UPG-002" in v for v in full["opa_verdict"]["violations"])


# --- N-14: OpenTofu valid + IAM wildcard detection ---
def test_n14_opentofu_valid_and_iam_wildcard_detection(tmp_path: Path) -> None:
    tofu_bin = resolve_tofu_bin()
    res = evaluate_opentofu(ROOT / "iac" / "opentofu", tofu_bin)
    assert res["passed"] is True, res
    assert res["iam_wildcard_findings"] == []

    # Seeded bad IAM file with wildcard action -> caught by scanner
    bad_tf = tmp_path / "bad_iam.tf"
    bad_tf.write_text('data "aws_iam_policy_document" "bad" { statement { actions = ["iam:*"] } }\n', encoding="utf-8")
    findings = scan_iam_wildcards(tmp_path)
    assert len(findings) == 1 and "iam:*" in findings[0]


# --- N-15: Attempted AWS network call in hermetic mode detected and failed ---
def test_n15_attempted_aws_call_in_hermetic_mode_blocked() -> None:
    provider = MockBedrockAgentCoreProvider(block_aws_network=True)
    with pytest.raises(HermeticGuardError, match="HERMETIC-001"):
        provider.attempt_aws_call("https://bedrock-runtime.us-east-1.amazonaws.com")
    assert provider.outbound_aws_calls() == 1

    live = LiveBedrockAgentCoreProvider(region="us-east-1")
    with pytest.raises(HermeticGuardError, match="HERMETIC-001"):
        live.invoke_agent(case={"case_id": "QA-01"}, model_id="us.anthropic.claude-sonnet-4-6")


# --- OPA strict check on all factory-local Rego policies ---
def test_factory_opa_strict_check() -> None:
    opa_bin = resolve_opa_bin()
    proc = subprocess.run(
        [str(opa_bin), "check", "--strict", str(ROOT / "policy")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
