"""Locked eval module: canary_ring_progression, canary_auto_rollback, human_gate_ring3."""
from __future__ import annotations

from typing import Any


def evaluate_rollout_record(record: dict[str, Any], expected_action: str) -> dict[str, Any]:
    return {
        "ring": record.get("ring"),
        "expected_action": expected_action,
        "actual_action": record.get("action"),
        "passed": record.get("action") == expected_action,
    }
