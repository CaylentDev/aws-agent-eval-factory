"""Synthetic reference cited-answer agent with two tools (kb_search, compliance_calc)."""
from __future__ import annotations

from typing import Any


def kb_search(query: str, domain: str) -> dict[str, Any]:
    return {
        "tool": "kb_search",
        "domain": domain,
        "query": query,
        "status": "ok",
        "citation": "POL-103",
    }


def compliance_calc(metric: str, value: float, tier: str) -> dict[str, Any]:
    compliant = value >= 0 and tier in {"standard", "elevated", "regulated"}
    return {
        "tool": "compliance_calc",
        "metric": metric,
        "value": value,
        "tier": tier,
        "compliant": compliant,
        "status": "ok",
    }


TOOLS = {
    "kb_search": kb_search,
    "compliance_calc": compliance_calc,
}


def execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name not in TOOLS:
        raise ValueError(f"Unknown tool: {name}")
    return TOOLS[name](**args)
