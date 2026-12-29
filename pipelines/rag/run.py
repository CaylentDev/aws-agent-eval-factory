"""Local deterministic RAG pipeline (retriever + grounded answer generator + PII/DLP redaction + OpenLineage)."""
from __future__ import annotations

import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_PIPE_DIR = Path(__file__).resolve().parents[1]
if str(_PIPE_DIR) not in sys.path:
    sys.path.insert(0, str(_PIPE_DIR))

from redact import redact_log_line, redact_text  # noqa: E402


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def retrieve(question: str, corpus: list[dict[str, Any]], top_k: int = 2) -> list[dict[str, Any]]:
    q_toks = _tokenize(question)
    scored = []
    for doc in corpus:
        d_toks = _tokenize(doc["title"] + " " + doc["text"])
        score = len(q_toks & d_toks)
        scored.append((score, doc))
    scored.sort(key=lambda x: (-x[0], x[1]["doc_id"]))
    top = []
    for score, doc in scored[:top_k]:
        if score > 0:
            # Apply PII/DLP scrubbing on retrieved context before passing to generator
            top.append({
                "doc_id": doc["doc_id"],
                "title": doc["title"],
                "text": redact_text(doc["text"]) or "",
                "score": score,
            })
    return top


def generate_grounded_answer(question: str, retrieved_docs: list[dict[str, Any]]) -> tuple[str, list[str]]:
    if not retrieved_docs:
        return "Insufficient policy context to answer.", []
    primary = retrieved_docs[0]
    cit = primary["doc_id"]
    answer = redact_text(f"According to {primary['title']} [{cit}]: {primary['text']}") or ""
    return answer, [cit]


def run_rag_pipeline(
    factory_root: Path,
    out_dir: Path,
    lineage_dir: Path | None = None,
    log_path: Path | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = str(uuid.uuid4())
    logs: list[str] = []

    def log(msg: str) -> None:
        logs.append(redact_log_line(msg))

    corpus = json.loads((factory_root / "fixtures" / "corpus.json").read_text(encoding="utf-8"))
    queries = json.loads((factory_root / "fixtures" / "queries.json").read_text(encoding="utf-8"))

    results = []
    for q in queries:
        t0 = time.perf_counter()
        docs = retrieve(q["question"], corpus, top_k=2)
        ans, cits = generate_grounded_answer(q["question"], docs)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        results.append({
            "query_id": q["query_id"],
            "question": q["question"],
            "retrieved_doc_ids": [d["doc_id"] for d in docs],
            "retrieved_contexts": [d["text"] for d in docs],
            "answer": ans,
            "citations": cits,
            "latency_ms": latency_ms,
        })
        log(f"[rag] answered {q['query_id']} with citations={cits} latency_ms={latency_ms}")

    answers_path = out_dir / "policy_answers.json"
    answers_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if lineage_dir is not None:
        lineage_dir.mkdir(parents=True, exist_ok=True)
        for et in ("START", "COMPLETE"):
            ev = {
                "eventType": et,
                "eventTime": datetime.now(timezone.utc).isoformat(),
                "run": {"runId": run_id},
                "job": {"namespace": factory_root.name, "name": "policy_assistant_rag"},
                "inputs": [{"namespace": "synthetic-fixtures", "name": "corpus"}],
                "outputs": [{"namespace": "staging-rag", "name": "policy_answers"}],
                "schemaURL": "https://openlineage.io/spec/2-0-2/OpenLineage.json",
            }
            (lineage_dir / f"{et.lower()}_{run_id}.json").write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")

    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("\n".join(logs) + "\n", encoding="utf-8")

    return {"run_id": run_id, "queries_answered": len(results), "answers_path": str(answers_path)}
