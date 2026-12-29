"""Locked RAG eval: answer faithfulness / groundedness >= 0.90."""
from __future__ import annotations

def evaluate(answers: list[dict], queries: list[dict], log_text: str = "") -> dict:
    qmap = {q["query_id"]: q["expected_keywords"] for q in queries}
    grounded = 0
    for a in answers:
        ans_l = a["answer"].lower()
        ctx_l = " ".join(a.get("retrieved_contexts", [])).lower()
        kws = qmap[a["query_id"]]
        if all(kw in ans_l and kw in ctx_l for kw in kws):
            grounded += 1
    score = grounded / len(queries) if queries else 0.0
    return {"id": "rag_answer_faithfulness", "passed": score >= 0.90, "score": score, "threshold": 0.90}
