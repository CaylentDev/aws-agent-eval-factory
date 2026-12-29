"""Zero-Data-Retention (ZDR) + DLP gateway over local AF_UNIX socket."""
from __future__ import annotations

import json
import os
import re
import socket
import tempfile
import threading
from pathlib import Path
from typing import Any

from pipelines.agent_eval.opa_client import opa_eval

PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE", re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
    ("AWS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("CARD", re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b")),
]


def count_pii_matches(text: str) -> int:
    return sum(len(pat.findall(text)) for _, pat in PII_PATTERNS)


def scrub_text(text: str) -> tuple[str, int]:
    redacted = text
    total = 0
    for label, pat in PII_PATTERNS:
        matches = pat.findall(redacted)
        total += len(matches)
        if matches:
            redacted = pat.sub(f"[REDACTED_{label}]", redacted)
    return redacted, total


def scrub_object(obj: Any) -> tuple[Any, int]:
    if isinstance(obj, str):
        return scrub_text(obj)
    if isinstance(obj, list):
        total = 0
        out = []
        for item in obj:
            s_item, n = scrub_object(item)
            total += n
            out.append(s_item)
        return out, total
    if isinstance(obj, dict):
        total = 0
        out = {}
        for k, v in obj.items():
            s_val, n = scrub_object(v)
            total += n
            out[k] = s_val
        return out, total
    return obj, 0


class UnixDlpGatewayServer:
    """Real AF_UNIX socket gateway enforcing ZDR + DLP scrubbing + OPA GW-001..003."""

    def __init__(
        self,
        socket_path: Path | None = None,
        data_classification: str = "confidential",
        zero_data_retention: bool = True,
        dlp_scrubbing_enabled: bool = True,
    ) -> None:
        self._tmp_dir = None
        if socket_path is None:
            self._tmp_dir = tempfile.TemporaryDirectory(prefix="zdr-dlp-gw-")
            socket_path = Path(self._tmp_dir.name) / "gateway.sock"
        self.socket_path = Path(socket_path)
        self.data_classification = data_classification
        self.zero_data_retention = zero_data_retention
        self.dlp_scrubbing_enabled = dlp_scrubbing_enabled
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.requests_served = 0
        self.total_redactions = 0

    def start(self) -> Path:
        if self.socket_path.exists():
            self.socket_path.unlink()
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(self.socket_path))
        self._sock.listen(16)
        self._sock.settimeout(0.2)
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        return self.socket_path

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
        if self._tmp_dir:
            self._tmp_dir.cleanup()

    def __enter__(self) -> "UnixDlpGatewayServer":
        self.start()
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.stop()

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                chunks: list[bytes] = []
                while True:
                    data = conn.recv(65536)
                    if not data:
                        break
                    chunks.append(data)
                if not chunks:
                    continue
                req = json.loads(b"".join(chunks).decode("utf-8"))
                payload = req.get("payload", {})
                if self.dlp_scrubbing_enabled:
                    scrubbed, redactions = scrub_object(payload)
                else:
                    scrubbed, redactions = payload, 0
                remaining_pii = count_pii_matches(json.dumps(scrubbed))
                deny = opa_eval(
                    "data.aws_agent_eval.gateway.deny",
                    {
                        "data_classification": self.data_classification,
                        "zero_data_retention": self.zero_data_retention,
                        "dlp_scrubbing_enabled": self.dlp_scrubbing_enabled,
                        "pii_matches": remaining_pii,
                    },
                )
                self.requests_served += 1
                self.total_redactions += redactions
                resp = {
                    "allowed": len(deny) == 0,
                    "violations": deny,
                    "zero_data_retention": self.zero_data_retention,
                    "redactions": redactions,
                    "remaining_pii": remaining_pii,
                    "payload": scrubbed if len(deny) == 0 else None,
                }
                conn.sendall(json.dumps(resp).encode("utf-8"))


def send_through_gateway(socket_path: Path, payload: Any) -> dict[str, Any]:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.connect(str(socket_path))
        client.sendall(json.dumps({"payload": payload}).encode("utf-8"))
        client.shutdown(socket.SHUT_WR)
        chunks: list[bytes] = []
        while True:
            buf = client.recv(65536)
            if not buf:
                break
            chunks.append(buf)
    resp = json.loads(b"".join(chunks).decode("utf-8"))
    if not resp.get("allowed"):
        raise PermissionError(f"ZDR+DLP gateway denied payload: {resp.get('violations')}")
    return resp
