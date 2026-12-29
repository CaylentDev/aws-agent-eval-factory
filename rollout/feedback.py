"""Contract C deterministic failure signatures and feedback intake."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pipelines.agent_eval.opa_client import factory_root, opa_eval


def build_failure_signature(
    *,
    agent_id: str,
    candidate_digest: str,
    failure_code: str,
    ring: str,
    metric_name: str,
    observed_value: float,
    threshold_value: float,
    short_code_summary: str,
) -> dict[str, Any]:
    sig_hash = hashlib.sha256(
        f"{agent_id}:{candidate_digest}:{failure_code}:{ring}:{metric_name}".encode("utf-8")
    ).hexdigest()[:12]
    return {
        "schema": "metafactory/contract-c-failure-signature/v1",
        "signature_id": f"sig-{sig_hash}",
        "observed_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "agent_id": agent_id,
        "candidate_digest": candidate_digest,
        "failure_code": failure_code,
        "ring": ring,
        "metric_name": metric_name,
        "observed_value": observed_value,
        "threshold_value": threshold_value,
        "short_code_summary": short_code_summary,
        "triage_status": "pending_triage",
    }


def validate_feedback_signature(payload: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    base_dir = root or factory_root()
    deny = opa_eval("data.aws_agent_eval.feedback.deny", payload, policy_dir=base_dir / "policy")
    return {"accepted": len(deny) == 0, "violations": deny}
