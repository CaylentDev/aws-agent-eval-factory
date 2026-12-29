"""Locked eval module: iac_opentofu_valid (tofu fmt -check, tofu validate, IAM least privilege)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any


WILDCARD_ACTION_RE = re.compile(r'"(\*|iam:\*|[a-z0-9-]+:\*)"')


def scan_iam_wildcards(tf_dir: Path) -> list[str]:
    findings: list[str] = []
    for tf_file in sorted(tf_dir.rglob("*.tf")):
        text = tf_file.read_text(encoding="utf-8")
        # Check Action blocks / lines in IAM policies
        in_actions = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                continue
            if re.search(r"\bactions\s*=|\bAction\b", stripped):
                in_actions = True
            if in_actions:
                m = WILDCARD_ACTION_RE.search(stripped)
                if m:
                    findings.append(f"{tf_file.name}:{lineno}: forbidden wildcard IAM action {m.group(0)}")
                if "]" in stripped or (":" in stripped and not stripped.endswith("[")):
                    in_actions = False
    return findings


def evaluate_opentofu(iac_dir: Path, tofu_bin: Path) -> dict[str, Any]:
    fmt = subprocess.run(
        [str(tofu_bin), "fmt", "-check", "-recursive", str(iac_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    validate_results: dict[str, dict[str, Any]] = {}
    for env in ("staging", "production"):
        env_dir = iac_dir / "envs" / env
        if (env_dir / ".terraform").exists():
            init_rc, init_err = 0, ""
        else:
            init_p = subprocess.run(
                [str(tofu_bin), "init", "-backend=false", "-input=false"],
                cwd=str(env_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            init_rc, init_err = init_p.returncode, init_p.stderr
        val_p = subprocess.run(
            [str(tofu_bin), "validate", "-json"],
            cwd=str(env_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        validate_results[env] = {
            "init_rc": init_rc,
            "validate_rc": val_p.returncode,
            "stderr": (init_err + val_p.stderr).strip(),
        }
    wildcards = scan_iam_wildcards(iac_dir)
    all_valid = (
        fmt.returncode == 0
        and all(v["init_rc"] == 0 and v["validate_rc"] == 0 for v in validate_results.values())
        and len(wildcards) == 0
    )
    return {
        "id": "iac_opentofu_valid",
        "passed": all_valid,
        "fmt_rc": fmt.returncode,
        "validate": validate_results,
        "iam_wildcard_findings": wildcards,
    }
