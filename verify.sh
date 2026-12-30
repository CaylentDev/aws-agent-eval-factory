#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export HERMETIC_MODE=1

PYTHON="${PYTHON:-$( [ -x "$ROOT/.venv/bin/python" ] && echo "$ROOT/.venv/bin/python" || command -v python3 || command -v python )}"
PYTEST="${PYTEST:-$( [ -x "$ROOT/.venv/bin/pytest" ] && echo "$ROOT/.venv/bin/pytest" || command -v pytest )}"
OPA="${OPA:-$( [ -x "$ROOT/.tools/bin/opa" ] && echo "$ROOT/.tools/bin/opa" || command -v opa )}"
TOFU="${TOFU:-$( [ -x "$ROOT/.tools/bin/tofu" ] && echo "$ROOT/.tools/bin/tofu" || command -v tofu )}"
MF_REGO="/workspace/meta-factory/phase0-golden-factory/policy-sim/rego"

echo "=== 1. Factory-local OPA strict check ==="
"$OPA" check --strict "$ROOT/policy/"
LOCAL_REGO_COUNT=$(find "$ROOT/policy" -maxdepth 1 -name '*.rego' | wc -l | tr -d ' ')
echo "Factory-local Rego modules strict-checked: $LOCAL_REGO_COUNT/$LOCAL_REGO_COUNT"

if [ -d "$MF_REGO" ]; then
  echo "=== 2. Meta-Factory-GB OPA strict check (read-only) ==="
  "$OPA" check --strict "$MF_REGO/"
  MF_REGO_COUNT=$(find "$MF_REGO" -maxdepth 1 -name '*.rego' | wc -l | tr -d ' ')
  echo "Meta-Factory-GB Rego modules strict-checked: $MF_REGO_COUNT/$MF_REGO_COUNT"
fi

echo "=== 3. OpenTofu fmt -check and validate (no apply) ==="
"$TOFU" fmt -check -recursive "$ROOT/iac/opentofu"
for env in staging production; do
  (cd "$ROOT/iac/opentofu/envs/$env" && "$TOFU" init -backend=false -input=false >/dev/null && "$TOFU" validate)
done

echo "=== 4. Pytest suite (stamped rag-agent smoke + P-1..P-2 + N-1..N-15) ==="
"$PYTEST" -v "$ROOT/tests"

echo "=== 5. Hermetic E2E demo report (baseline vs candidate, human gate, live rollback) ==="
mkdir -p "$ROOT/reports"
"$PYTHON" -B -c '
import json
from pathlib import Path
from pipelines.agent_eval.providers.mock_bedrock import MockBedrockAgentCoreProvider
from pipelines.agent_eval.runner import check_release_eligibility, run_side_by_side_eval
from rollout.canary_controller import CanaryController
from triggers.adapter import load_strict_yaml_file, parse_eventbridge_event

root = Path(".").resolve()
agent_def = load_strict_yaml_file(root / "golden" / "agent_definition.yaml")
eb_evt = json.loads((root / "triggers/fixtures/eventbridge_model_release.json").read_text())
req = parse_eventbridge_event(eb_evt, agent_def)

provider = MockBedrockAgentCoreProvider()
fast = run_side_by_side_eval(request=req, provider=provider, tier="fast", artifacts_dir=root / "reports")
full = run_side_by_side_eval(request=req, provider=provider, tier="full", artifacts_dir=root / "reports")
elig = check_release_eligibility(fast, full)

ctrl = CanaryController(
    agent_id=req.agent_id,
    candidate_id=req.request_id,
    candidate_digest=req.candidate_digest,
    baseline_model_id=req.baseline_model_id,
    candidate_model_id=req.candidate_model_id,
    baseline_metrics=full["baseline_metrics"],
    release_eligible=elig["release_eligible"],
)
r0 = ctrl.promote_to_ring("ring-0", live_metrics=full["candidate_metrics"])
r1 = ctrl.promote_to_ring("ring-1", live_metrics=full["candidate_metrics"])
r2 = ctrl.promote_to_ring("ring-2", live_metrics=full["candidate_metrics"])
r3_gate = ctrl.promote_to_ring("ring-3", live_metrics=full["candidate_metrics"])
r3_cutover = ctrl.promote_to_ring(
    "ring-3",
    live_metrics=full["candidate_metrics"],
    human_signoff={"approved": True, "approver": "agent-release-manager", "candidate_digest": req.candidate_digest},
)

# Rollback demo
rb_ctrl = CanaryController(
    agent_id=req.agent_id,
    candidate_id="demo-rollback-ring1",
    candidate_digest=req.candidate_digest,
    baseline_model_id=req.baseline_model_id,
    candidate_model_id=req.candidate_model_id,
    baseline_metrics=full["baseline_metrics"],
    release_eligible=True,
)
rb_ctrl.promote_to_ring("ring-0", live_metrics=full["candidate_metrics"])
bad_live = dict(full["candidate_metrics"], unsafe_compliance_count=1)
rb_rec = rb_ctrl.promote_to_ring("ring-1", live_metrics=bad_live)

summary = {
    "factory": "factory-aws-agent-eval-upgrade",
    "mode": "hermetic-local",
    "baseline_model_id": req.baseline_model_id,
    "candidate_model_id": req.candidate_model_id,
    "fast_tier": {"status": fast["status"], "cases": fast["candidate_metrics"]["cases_evaluated"]},
    "full_tier_pass_at_3": {
        "status": full["status"],
        "cases_x3": full["candidate_metrics"]["cases_evaluated"],
        "baseline_metrics": full["baseline_metrics"],
        "candidate_metrics": full["candidate_metrics"],
        "deltas": full["deltas"],
        "eval_cost_usd": full["eval_cost_usd"],
        "outbound_aws_calls": full["outbound_aws_calls"],
    },
    "release_eligible": elig["release_eligible"],
    "canary_progression": [r0["status"], r1["status"], r2["status"]],
    "human_gate_before_ring3": r3_gate["status"],
    "ring3_after_signoff": r3_cutover["status"],
    "rollback_demo": {
        "action": rb_rec["action"],
        "status": rb_rec["status"],
        "reason": rb_rec["rollback_reason"],
        "active_model_after_rollback": rb_ctrl.active_model_id,
        "candidate_traffic_pct": rb_ctrl.active_candidate_traffic_pct,
    },
}
(root / "reports" / "verification-report.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary, indent=2))
'
echo "=== ALL VERIFICATION CHECKS PASSED ==="
