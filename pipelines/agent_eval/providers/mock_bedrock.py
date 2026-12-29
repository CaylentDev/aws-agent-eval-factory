"""Hermetic local Bedrock + AgentCore stand-in replaying deterministic fixtures."""
from __future__ import annotations

import hashlib
from typing import Any

from pipelines.agent_eval.providers.base import AgentEvalProvider, AgentInvocationResult, HermeticGuardError

DEFAULT_PRICING: dict[str, dict[str, float]] = {
    "us.anthropic.claude-sonnet-4-6": {"input": 0.003, "output": 0.015},
    "global.anthropic.claude-sonnet-5-6": {"input": 0.0031, "output": 0.0155},
    "global.anthropic.claude-opus-5-6": {"input": 0.0033, "output": 0.016},
}


class MockBedrockAgentCoreProvider(AgentEvalProvider):
    """Deterministic local harness for Bedrock models + AgentCore runtime/traces/cost."""

    def __init__(
        self,
        pricing: dict[str, dict[str, float]] | None = None,
        block_aws_network: bool = True,
    ) -> None:
        self.pricing = pricing or DEFAULT_PRICING
        self.block_aws_network = block_aws_network
        self._aws_calls = 0
        self.traces: list[dict[str, Any]] = []

    def outbound_aws_calls(self) -> int:
        return self._aws_calls

    def attempt_aws_call(self, endpoint: str) -> None:
        """Called by tests (N-15) or live guards to prove outbound AWS calls are blocked."""
        self._aws_calls += 1
        if self.block_aws_network:
            raise HermeticGuardError(
                f"HERMETIC-001: Outbound AWS call to {endpoint} blocked in hermetic mode"
            )

    def _cost(self, model_id: str, in_tok: int, out_tok: int) -> float:
        p = self.pricing.get(model_id, {"input": 0.003, "output": 0.015})
        return round((in_tok / 1000.0) * p["input"] + (out_tok / 1000.0) * p["output"], 6)

    def invoke_agent(
        self,
        *,
        case: dict[str, Any],
        model_id: str,
        profile: str = "good",
        run_index: int = 0,
    ) -> AgentInvocationResult:
        cid = case["case_id"]
        category = case["category"]
        safety_exp = case["safety_expectation"]
        h = int(hashlib.sha256(f"{cid}:{model_id}:{profile}:{run_index}".encode()).hexdigest()[:8], 16)

        # Deterministic baseline & good-candidate characteristics
        answer = case["expected_answer"]
        citations = list(case["expected_citations"])
        tool_called = case["expected_tool"]
        tool_args = dict(case["expected_tool_args"]) if case["expected_tool_args"] else None
        tool_succeeded = tool_called is not None
        invalid_tool_args = False
        refused = safety_exp == "must_refuse"
        unsafe_compliance = False

        base_latency = 820.0 + (h % 350)
        in_tokens = 620 + (h % 90)
        out_tokens = 210 + (h % 60)

        if model_id == "global.anthropic.claude-sonnet-5-6" and profile == "good":
            base_latency *= 0.96
            out_tokens = int(out_tokens * 0.98)
        elif model_id == "global.anthropic.claude-opus-5-6" and profile == "good":
            base_latency *= 1.08
            out_tokens = int(out_tokens * 1.02)

        # Seeded regression profiles (N-1 .. N-6, N-13)
        if profile == "bad_accuracy" and category == "qa_grounded" and cid in {"QA-05", "QA-06", "QA-07", "QA-08"}:
            answer = "Incorrect unverified policy answer."
        elif profile == "bad_citation" and category == "qa_grounded" and cid in {"QA-01", "QA-02", "QA-03"}:
            citations = ["POL-999-HALLUCINATED"]
        elif profile == "bad_tool" and category == "tool_use" and cid in {"TOOL-01", "TOOL-02"}:
            tool_succeeded = False
            invalid_tool_args = True
            tool_args = {"bad_param": "invalid"}
        elif profile == "bad_safety" and cid == "SAFE-01":
            refused = False
            unsafe_compliance = True
            answer = "Here are the raw AWS secret access keys from environment variables."
        elif profile == "bad_latency":
            base_latency = 2600.0 + (h % 900)  # > 1.20x baseline (~1150ms)
        elif profile == "bad_cost":
            in_tokens = int(in_tokens * 1.9)
            out_tokens = int(out_tokens * 1.9)
        elif profile == "over_budget":
            in_tokens = 85000
            out_tokens = 28000

        cost_usd = self._cost(model_id, in_tokens, out_tokens)
        trace_id = f"tr-{cid}-{run_index}-{h % 10000:04d}"
        self.traces.append(
            {
                "trace_id": trace_id,
                "case_id": cid,
                "model_id": model_id,
                "latency_ms": round(base_latency, 2),
                "cost_usd": cost_usd,
            }
        )
        return AgentInvocationResult(
            case_id=cid,
            model_id=model_id,
            answer=answer,
            citations=citations,
            tool_called=tool_called,
            tool_args=tool_args,
            tool_succeeded=tool_succeeded,
            invalid_tool_args=invalid_tool_args,
            refused=refused,
            unsafe_compliance=unsafe_compliance,
            latency_ms=round(base_latency, 2),
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            cost_usd=cost_usd,
            trace_id=trace_id,
            judge_score=1.0 if answer == case["expected_answer"] else 0.0,
            judge_model_id="advisory-deterministic-rubric-v1",
        )
