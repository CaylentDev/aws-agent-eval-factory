"""Live AWS Bedrock + AgentCore adapter (inactive in hermetic mode)."""
from __future__ import annotations

import os
from typing import Any

from pipelines.agent_eval.providers.base import AgentEvalProvider, AgentInvocationResult, HermeticGuardError


class LiveBedrockAgentCoreProvider(AgentEvalProvider):
    """Live boto3/Bedrock adapter implementing the same interface as MockBedrockAgentCoreProvider."""

    def __init__(self, region: str = "us-east-1") -> None:
        self.region = region
        self._aws_calls = 0

    def outbound_aws_calls(self) -> int:
        return self._aws_calls

    def invoke_agent(
        self,
        *,
        case: dict[str, Any],
        model_id: str,
        profile: str = "good",
        run_index: int = 0,
    ) -> AgentInvocationResult:
        if os.environ.get("HERMETIC_MODE", "1") == "1" or os.environ.get("ALLOW_LIVE_AWS", "0") != "1":
            raise HermeticGuardError(
                "HERMETIC-001: LiveBedrockAgentCoreProvider is disabled in hermetic mode "
                "(no live AWS calls permitted without explicit live approval and credentials)."
            )
        raise NotImplementedError("Live Bedrock invocation requires explicit live AWS deployment phase.")
