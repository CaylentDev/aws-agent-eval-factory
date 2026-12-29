"""Strict YAML parser and EventBridge / GitHub Actions trigger adapters."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class DuplicateKeyError(ValueError):
    """Raised when strict YAML detects duplicate keys."""


class _StrictUniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise DuplicateKeyError(f"Strict YAML violation: duplicate key {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictUniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping,
)


def load_strict_yaml(text: str) -> Any:
    return yaml.load(text, Loader=_StrictUniqueKeyLoader)


def load_strict_yaml_file(path: Path) -> Any:
    return load_strict_yaml(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class UpgradeRequest:
    request_id: str
    trigger_source: str
    agent_id: str
    baseline_model_id: str
    candidate_model_id: str
    change_type: str
    prompt_hash: str
    tool_versions: dict[str, str]
    candidate_profile: str = "good"

    @property
    def candidate_digest(self) -> str:
        canonical = json.dumps(
            {
                "agent_id": self.agent_id,
                "candidate_model_id": self.candidate_model_id,
                "change_type": self.change_type,
                "prompt_hash": self.prompt_hash,
                "tool_versions": self.tool_versions,
                "candidate_profile": self.candidate_profile,
            },
            sort_keys=True,
        )
        return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def validate_upgrade_request(req: UpgradeRequest) -> None:
    if not req.agent_id or not req.baseline_model_id or not req.candidate_model_id:
        raise ValueError("Missing required agent_id, baseline_model_id, or candidate_model_id")
    if req.change_type == "model_upgrade" and req.baseline_model_id == req.candidate_model_id:
        raise ValueError("Candidate model_id must differ from baseline_model_id for model_upgrade")


def parse_eventbridge_event(event: dict[str, Any], agent_def: dict[str, Any]) -> UpgradeRequest:
    detail_type = event.get("detail-type", "")
    detail = event.get("detail", {})
    source = event.get("source", "")
    if source not in {"aws.bedrock", "aws.events", "metafactory.agentcore"}:
        raise ValueError(f"Unsupported EventBridge source: {source}")
    tools = {t["name"]: t["version"] for t in agent_def["tools"]}
    req = UpgradeRequest(
        request_id=event.get("id", "eb-evt-001"),
        trigger_source=f"eventbridge:{detail_type}",
        agent_id=detail.get("agent_id", agent_def["agent_id"]),
        baseline_model_id=detail.get("baseline_model_id", agent_def["baseline_model_id"]),
        candidate_model_id=detail["candidate_model_id"],
        change_type=detail.get("change_type", "model_upgrade"),
        prompt_hash=detail.get("prompt_hash", agent_def["prompt_template_hash"]),
        tool_versions=detail.get("tool_versions", tools),
        candidate_profile=detail.get("candidate_profile", "good"),
    )
    validate_upgrade_request(req)
    return req


def parse_github_actions_event(event: dict[str, Any], agent_def: dict[str, Any]) -> UpgradeRequest:
    pr = event.get("pull_request", {})
    meta = event.get("upgrade", {})
    tools = {t["name"]: t["version"] for t in agent_def["tools"]}
    req = UpgradeRequest(
        request_id=f"gha-pr-{pr.get('number', 0)}",
        trigger_source="github_actions:pull_request",
        agent_id=meta.get("agent_id", agent_def["agent_id"]),
        baseline_model_id=meta.get("baseline_model_id", agent_def["baseline_model_id"]),
        candidate_model_id=meta["candidate_model_id"],
        change_type=meta.get("change_type", "prompt_edit"),
        prompt_hash=meta.get("prompt_hash", agent_def["prompt_template_hash"]),
        tool_versions=meta.get("tool_versions", tools),
        candidate_profile=meta.get("candidate_profile", "good"),
    )
    validate_upgrade_request(req)
    return req
