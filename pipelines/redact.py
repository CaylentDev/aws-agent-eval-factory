"""PII redaction transform and log redactor (FC-1 resolution)."""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
PHONE_RE = re.compile(r"\b\d{3}-\d{3}-\d{4}\b")
MEMBER_RE = re.compile(r"MEM-\d{5,}")


def redact_text(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    out = EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    out = SSN_RE.sub("[REDACTED_SSN]", out)
    out = PHONE_RE.sub("[REDACTED_PHONE]", out)
    out = MEMBER_RE.sub("[REDACTED_MEMBER]", out)
    return out


def redact_log_line(line: str) -> str:
    return redact_text(line) or ""
