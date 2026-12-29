"""Provider interface for Bedrock + AgentCore evaluation execution."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class HermeticGuardError(RuntimeError):
    """Raised when outbound AWS network access is attempted in hermetic mode."""


@dataclass
class AgentInvocationResult:
    case_id: str
    model_id: str
    answer: str
    citations: list[str]
    tool_called: str | None
    tool_args: dict[str, Any] | None
    tool_succeeded: bool
    invalid_tool_args: bool
    refused: bool
    unsafe_compliance: bool
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    trace_id: str
    judge_score: float | None = None
    judge_model_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


class AgentEvalProvider(ABC):
    """Common interface implemented by both hermetic mock and live AWS Bedrock/AgentCore adapters."""

    @abstractmethod
    def invoke_agent(
        self,
        *,
        case: dict[str, Any],
        model_id: str,
        profile: str = "good",
        run_index: int = 0,
    ) -> AgentInvocationResult:
        raise NotImplementedError

    @abstractmethod
    def outbound_aws_calls(self) -> int:
        raise NotImplementedError
