"""Fail-closed OPA CLI evaluator for factory-local policies."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class OpaError(RuntimeError):
    """Raised when OPA is missing, policy is missing, or evaluation fails closed."""


def factory_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_opa_bin(opa_bin: str | Path | None = None) -> Path:
    candidates: list[Path] = []
    if opa_bin:
        candidates.append(Path(opa_bin))
    env_bin = os.environ.get("OPA_BIN")
    if env_bin:
        candidates.append(Path(env_bin))
    candidates.append(factory_root() / ".tools" / "bin" / "opa")
    candidates.append(Path("/workspace/meta-factory/phase0-golden-factory/tools/bin/opa"))
    for cand in candidates:
        if cand.exists() and os.access(cand, os.X_OK):
            return cand
    raise OpaError("FAIL-CLOSED: OPA binary not found; cannot evaluate policy gates")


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
