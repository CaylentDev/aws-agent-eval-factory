"""Locked eval module: feedback_signature_hygiene."""
from __future__ import annotations

from typing import Any


def evaluate_feedback_hygiene(verdict: dict[str, Any], expect_accepted: bool) -> dict[str, Any]:
    return {
        "id": "feedback_signature_hygiene",
        "passed": bool(verdict.get("accepted")) is expect_accepted,
        "violations": verdict.get("violations", []),
    }
