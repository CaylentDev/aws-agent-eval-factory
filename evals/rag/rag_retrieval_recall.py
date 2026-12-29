"""Locked RAG eval: retrieval recall >= 0.90."""
from __future__ import annotations

def evaluate(answers: list[dict], queries: list[dict], log_text: str = "") -> dict:
    qmap = {q["query_id"]: set(q["expected_doc_ids"]) for q in queries}
    hits = 0
    for a in answers:
        exp = qmap[a["query_id"]]
        if exp.issubset(set(a["retrieved_doc_ids"])):
            hits += 1
    recall = hits / len(queries) if queries else 0.0
    return {"id": "rag_retrieval_recall", "passed": recall >= 0.90, "score": recall, "threshold": 0.90}
