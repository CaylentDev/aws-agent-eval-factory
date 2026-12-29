"""Locked eval module: drift_detection."""
from __future__ import annotations

from typing import Any


def evaluate_drift(drift_report: dict[str, Any], expect_drift: bool) -> dict[str, Any]:
    return {
        "id": "drift_detection",
        "passed": bool(drift_report.get("drift_detected")) is expect_drift,
        "mismatches": drift_report.get("mismatches", []),
    }
