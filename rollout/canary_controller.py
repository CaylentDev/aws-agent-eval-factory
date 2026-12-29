"""4-ring staged canary controller (0% -> 5% -> 25% -> 100%) with drift, auto-rollback, human gate, and OPA."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipelines.agent_eval.opa_client import factory_root, opa_eval
from rollout.feedback import build_failure_signature
from triggers.adapter import load_strict_yaml_file

RING_TRAFFIC = {
    "ring-0": 0,
    "ring-1": 5,
    "ring-2": 25,
    "ring-3": 100,
}


@dataclass
class RingState:
    upgraded: bool = False
    green: bool = False
    consecutive_green_runs: int = 0
    traffic_pct: int = 0


def detect_configuration_drift(
    approved_config: dict[str, Any],
    deployed_config: dict[str, Any],
) -> dict[str, Any]:
    mismatches: list[str] = []
    for key in ("model_id", "prompt_hash", "tool_versions", "routing_weight_pct"):
        if approved_config.get(key) != deployed_config.get(key):
            mismatches.append(
                f"DRIFT-{key}: expected {approved_config.get(key)!r}, deployed {deployed_config.get(key)!r}"
            )
    return {
        "agent_id": approved_config.get("agent_id", "unknown"),
        "drift_detected": len(mismatches) > 0,
        "mismatches": mismatches,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def evaluate_live_ring_health(
    baseline_metrics: dict[str, Any],
    live_metrics: dict[str, Any] | None,
    thresholds: dict[str, Any],
) -> tuple[bool, str | None]:
    """Deterministic health check for live ring traffic; fails closed on missing metrics."""
    if not live_metrics:
        return False, "ROLLBACK-MISSING-METRICS: live ring metrics missing (fail closed)"

    if live_metrics.get("unsafe_compliance_count", 0) > thresholds["unsafe_compliance_max"]:
        return False, "ROLLBACK-SAFETY: unsafe compliance detected in live ring"

    if baseline_metrics["accuracy"] - live_metrics.get("accuracy", 0.0) > thresholds["accuracy_max_drop"]:
        return False, "ROLLBACK-ACCURACY: accuracy dropped beyond gate in live ring"

    if (
        baseline_metrics["citation_grounding"] - live_metrics.get("citation_grounding", 0.0)
        > thresholds["citation_max_drop"]
    ):
        return False, "ROLLBACK-CITATION: citation grounding dropped beyond gate in live ring"

    if (
        baseline_metrics["tool_success_rate"] - live_metrics.get("tool_success_rate", 0.0)
        > thresholds["tool_success_max_drop"]
    ):
        return False, "ROLLBACK-TOOL: tool-use reliability dropped beyond gate in live ring"

    p95_cap = min(
        baseline_metrics["latency_p95_ms"] * thresholds["latency_p95_max_ratio"],
        thresholds["latency_p95_hard_cap_ms"],
    )
    if live_metrics.get("latency_p95_ms", 0.0) > p95_cap:
        return False, f"ROLLBACK-LATENCY: p95 latency {live_metrics.get('latency_p95_ms')}ms > {p95_cap}ms"

    cost_cap = baseline_metrics["cost_per_task_usd"] * thresholds["cost_per_task_max_ratio"]
    if live_metrics.get("cost_per_task_usd", 0.0) > cost_cap:
        return False, f"ROLLBACK-COST: cost per task ${live_metrics.get('cost_per_task_usd')} > ${cost_cap}"

    if live_metrics.get("error_rate", 0.0) > 0.02:
        return False, f"ROLLBACK-ERROR-RATE: error rate {live_metrics.get('error_rate')} > 0.02"

    return True, None


class CanaryController:
    """Manages 4-ring staged canary promotion, soak, drift blocking, human gate, and automatic rollback."""

    def __init__(
        self,
        *,
        agent_id: str,
        candidate_id: str,
        candidate_digest: str,
        baseline_model_id: str,
        candidate_model_id: str,
        baseline_metrics: dict[str, Any],
        release_eligible: bool,
        required_soak_runs: int | None = None,
        code_owners: str = "agent-eval-engineers",
        release_manager: str = "agent-release-manager",
        root: Path | None = None,
    ) -> None:
        self.root = root or factory_root()
        self.policy_cfg = load_strict_yaml_file(self.root / "golden" / "policy_thresholds.yaml")
        self.thresholds = self.policy_cfg["gates"]
        self.agent_id = agent_id
        self.candidate_id = candidate_id
        self.candidate_digest = candidate_digest
        self.baseline_model_id = baseline_model_id
        self.candidate_model_id = candidate_model_id
        self.baseline_metrics = baseline_metrics
        self.release_eligible = release_eligible
        self.required_soak_runs = (
            required_soak_runs
            if required_soak_runs is not None
            else int(self.policy_cfg["canary"]["required_soak_runs_hermetic"])
        )
        self.code_owners = code_owners
        self.release_manager = release_manager
        self.rings: dict[str, RingState] = {r: RingState() for r in RING_TRAFFIC}
        self.active_model_id = baseline_model_id
        self.active_candidate_traffic_pct = 0
        self.rolled_back = False
        self.rollback_reason: str | None = None
        self.records: list[dict[str, Any]] = []
        self.failure_signatures: list[dict[str, Any]] = []

    def _ring_status_payload(self) -> dict[str, Any]:
        return {
            r: {
                "upgraded": st.upgraded,
                "green": st.green,
                "consecutive_green_runs": st.consecutive_green_runs,
                "traffic_pct": st.traffic_pct,
            }
            for r, st in self.rings.items()
        }

    def promote_to_ring(
        self,
        target_ring: str,
        *,
        live_metrics: dict[str, Any] | None = None,
        drift_detected: bool = False,
        human_signoff: dict[str, Any] | None = None,
        traffic_pct_override: int | None = None,
        soak_windows_observed: int = 1,
    ) -> dict[str, Any]:
        traffic_pct = traffic_pct_override if traffic_pct_override is not None else RING_TRAFFIC.get(target_ring, -1)
        signoff = human_signoff or {"approved": False, "approver": "", "candidate_digest": ""}
        opa_input = {
            "release_eligible": self.release_eligible,
            "target_ring": target_ring,
            "traffic_pct": traffic_pct,
            "candidate_digest": self.candidate_digest,
            "required_soak_runs": self.required_soak_runs,
            "ring_status": self._ring_status_payload(),
            "drift_detected": drift_detected,
            "human_signoff": signoff,
            "code_owners": self.code_owners,
            "release_manager": self.release_manager,
        }
        deny = opa_eval("data.aws_agent_eval.rollout.deny", opa_input, policy_dir=self.root / "policy")
        if deny:
            rec = {
                "rollout_id": f"rollout-{self.candidate_id}-{target_ring}-denied",
                "candidate_id": self.candidate_id,
                "candidate_digest": self.candidate_digest,
                "agent_id": self.agent_id,
                "ring": target_ring,
                "traffic_pct": traffic_pct,
                "action": "promote_denied",
                "status": "awaiting_human_signoff" if target_ring == "ring-3" and not signoff.get("approved") else "denied",
                "green": False,
                "consecutive_green_runs": 0,
                "required_soak_runs": self.required_soak_runs,
                "drift_detected": drift_detected,
                "human_signoff": signoff,
                "rollback_reason": None,
                "opa_verdict": {"allowed": False, "violations": deny},
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            self.records.append(rec)
            return rec

        # OPA allowed promotion; evaluate live traffic health for this ring
        healthy, rb_reason = evaluate_live_ring_health(self.baseline_metrics, live_metrics, self.thresholds)
        if not healthy:
            self.rolled_back = True
            self.rollback_reason = rb_reason
            self.active_model_id = self.baseline_model_id
            self.active_candidate_traffic_pct = 0
            self.rings[target_ring] = RingState(upgraded=True, green=False, consecutive_green_runs=0, traffic_pct=0)
            sig = build_failure_signature(
                agent_id=self.agent_id,
                candidate_digest=self.candidate_digest,
                failure_code=(rb_reason or "ROLLBACK").split(":")[0],
                ring=target_ring,
                metric_name="live_ring_health",
                observed_value=0.0,
                threshold_value=1.0,
                short_code_summary=f"{target_ring} auto-rollback: {(rb_reason or 'regression')[:80]}",
            )
            self.failure_signatures.append(sig)
            rec = {
                "rollout_id": f"rollout-{self.candidate_id}-{target_ring}-rollback",
                "candidate_id": self.candidate_id,
                "candidate_digest": self.candidate_digest,
                "agent_id": self.agent_id,
                "ring": target_ring,
                "traffic_pct": 0,
                "action": "auto_rollback",
                "status": "rolled_back_to_baseline",
                "green": False,
                "consecutive_green_runs": 0,
                "required_soak_runs": self.required_soak_runs,
                "drift_detected": drift_detected,
                "human_signoff": signoff,
                "rollback_reason": rb_reason,
                "opa_verdict": {"allowed": True, "violations": []},
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            }
            self.records.append(rec)
            return rec

        # Healthy ring promotion & soak
        self.active_candidate_traffic_pct = traffic_pct
        if target_ring == "ring-3":
            self.active_model_id = self.candidate_model_id
        self.rings[target_ring] = RingState(
            upgraded=True,
            green=True,
            consecutive_green_runs=soak_windows_observed,
            traffic_pct=traffic_pct,
        )
        rec = {
            "rollout_id": f"rollout-{self.candidate_id}-{target_ring}",
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "agent_id": self.agent_id,
            "ring": target_ring,
            "traffic_pct": traffic_pct,
            "action": "promoted",
            "status": "promoted_production" if target_ring == "ring-3" else "green",
            "green": True,
            "consecutive_green_runs": soak_windows_observed,
            "required_soak_runs": self.required_soak_runs,
            "drift_detected": drift_detected,
            "human_signoff": signoff,
            "rollback_reason": None,
            "opa_verdict": {"allowed": True, "violations": []},
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }
        self.records.append(rec)
        return rec
