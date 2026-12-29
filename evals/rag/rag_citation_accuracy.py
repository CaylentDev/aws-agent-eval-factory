"""Locked RAG eval: every answer cites at least one retrieved doc_id (accuracy == 1.0)."""
from __future__ import annotations

def evaluate(answers: list[dict], queries: list[dict], log_text: str = "") -> dict:
    valid = 0
    for a in answers:
        cits = a.get("citations", [])
        if cits and all(c in a["retrieved_doc_ids"] and f"[{c}]" in a["answer"] for c in cits):
            valid += 1
    score = valid / len(answers) if answers else 0.0
    return {"id": "rag_citation_accuracy", "passed": score >= 1.0, "score": score, "threshold": 1.0}
