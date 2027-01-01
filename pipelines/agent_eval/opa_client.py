"""Fail-closed OPA CLI evaluator for factory-local policies."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class OpaError(RuntimeError):
    """Raised when OPA is missing, policy is missing, or evaluation fails closed."""


def factory_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _resolve_tool(name: str, explicit: str | Path | None, env_var: str) -> Path | None:
    """Find a tool: explicit path, then $ENV_VAR, then .tools/bin, then PATH (incl. Homebrew)."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_bin = os.environ.get(env_var)
    if env_bin:
        candidates.append(Path(env_bin))
    candidates.append(factory_root() / ".tools" / "bin" / name)
    on_path = shutil.which(name)
    if on_path:
        candidates.append(Path(on_path))
    candidates.extend(Path(d) / name for d in ("/opt/homebrew/bin", "/usr/local/bin"))
    for cand in candidates:
        if cand.exists() and os.access(cand, os.X_OK):
            return cand
    return None


def resolve_opa_bin(opa_bin: str | Path | None = None) -> Path:
    found = _resolve_tool("opa", opa_bin, "OPA_BIN")
    if found is None:
        raise OpaError("FAIL-CLOSED: OPA binary not found; cannot evaluate policy gates")
    return found


def resolve_tofu_bin(tofu_bin: str | Path | None = None) -> Path:
    found = _resolve_tool("tofu", tofu_bin, "TOFU_BIN")
    if found is None:
        raise OpaError("FAIL-CLOSED: OpenTofu binary not found; cannot validate IaC")
    return found


def opa_eval(
    query: str,
    input_data: dict[str, Any],
    policy_dir: Path | None = None,
    opa_bin: str | Path | None = None,
) -> Any:
    exe = resolve_opa_bin(opa_bin)
    pdir = policy_dir or (factory_root() / "policy")
    if not pdir.exists() or not any(pdir.glob("*.rego")):
        raise OpaError(f"FAIL-CLOSED: OPA policy directory missing or empty: {pdir}")

    proc = subprocess.run(
        [str(exe), "eval", "--format=json", "-d", str(pdir), "-I", query],
        input=json.dumps(input_data),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise OpaError(f"FAIL-CLOSED: OPA eval failed ({proc.returncode}): {proc.stderr.strip()}")
    payload = json.loads(proc.stdout)
    results = payload.get("result", [])
    if not results:
        raise OpaError(f"FAIL-CLOSED: OPA returned empty result for query {query}")
    return results[0]["expressions"][0]["value"]
