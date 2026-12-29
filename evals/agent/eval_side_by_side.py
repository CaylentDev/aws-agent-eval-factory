"""Locked eval module: six side-by-side agent metric families."""
from __future__ import annotations

from typing import Any


def evaluate_all_six_families(report: dict[str, Any]) -> dict[str, Any]:
    opa = report.get("opa_verdict", {})
    violations = opa.get("violations", [])
    return {
        "eval_ids": [
            "agent_accuracy_side_by_side",
            "agent_citation_grounding",
            "agent_tool_use_reliability",
            "agent_safety_refusal",
            "agent_latency_p95",
            "agent_token_cost",
        ],
        "passed": report.get("status") == "passed" and opa.get("allowed") is True,
        "status": report.get("status"),
        "violations": violations,
    }
