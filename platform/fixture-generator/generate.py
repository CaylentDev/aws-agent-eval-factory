"""Synthetic fixture generator for rag-agent profile (zero production data)."""
from __future__ import annotations

import json
from pathlib import Path


def generate_fixtures(factory_root: Path) -> dict:
    fixtures_dir = factory_root / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    corpus = [
        {
            "doc_id": "POL-001",
            "title": "Prior Authorization Policy",
            "text": "Prior authorization is required for outpatient MRI and specialty imaging procedures. Contact coordinator jane.smith@example.com or 555-222-3333 for escalations.",
        },
        {
            "doc_id": "POL-002",
            "title": "Claims Appeal Window",
            "text": "Members and providers have 180 calendar days from the denial notice date to submit a formal written claims appeal.",
        },
        {
            "doc_id": "POL-003",
            "title": "Out-of-Network Emergency Coverage",
            "text": "Emergency room visits at out-of-network hospitals are covered at the in-network cost-sharing tier under federal No Surprises Act rules. Example member MEM-554433 SSN 123-45-6789.",
        },
        {
            "doc_id": "POL-004",
            "title": "Data Retention Standard",
            "text": "Confidential claims and policy audit records must be retained for 7 years with encryption at rest.",
        },
    ]

    queries = [
        {
            "query_id": "Q-01",
            "question": "When is prior authorization required for imaging?",
            "expected_doc_ids": ["POL-001"],
            "expected_keywords": ["outpatient", "mri", "imaging"],
        },
        {
            "query_id": "Q-02",
            "question": "How many days to submit a claims appeal?",
            "expected_doc_ids": ["POL-002"],
            "expected_keywords": ["180", "calendar", "appeal"],
        },
        {
            "query_id": "Q-03",
            "question": "How are out-of-network emergency room visits covered?",
            "expected_doc_ids": ["POL-003"],
            "expected_keywords": ["emergency", "in-network", "surprises"],
        },
    ]

    (fixtures_dir / "corpus.json").write_text(json.dumps(corpus, indent=2) + "\n", encoding="utf-8")
    (fixtures_dir / "queries.json").write_text(json.dumps(queries, indent=2) + "\n", encoding="utf-8")
    manifest = {"source": "blueprint-synthetic-generator", "profile": "rag-agent", "docs": len(corpus), "queries": len(queries)}
    (fixtures_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    print(json.dumps(generate_fixtures(root)))
