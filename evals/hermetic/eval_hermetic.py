"""Locked eval module: hermetic_no_aws_calls."""
from __future__ import annotations

from typing import Any


def evaluate_hermetic(report: dict[str, Any]) -> dict[str, Any]:
    calls = int(report.get("outbound_aws_calls", -1))
    return {
        "id": "hermetic_no_aws_calls",
        "outbound_aws_calls": calls,
        "passed": calls == 0,
    }
