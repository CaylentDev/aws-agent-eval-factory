---
spec_contract:
  schema: metafactory/spec-contract/v1
  risk_tier: standard
  allowed_paths: [pipelines/, orchestration/]
  locked_paths: [contracts/, evals/]
  datasets:
    inputs:
      - { name: policy_corpus, classification: confidential }
    outputs:
      - { name: policy_answers, format: jsonl, partition_by: [run_date], classification: confidential }
  contracts:
    - contracts/policy_answers.contract.yaml
  evals:
    - { id: rag_retrieval_recall, path: evals/rag/, threshold: "score >= 0.90" }
    - { id: rag_answer_faithfulness, path: evals/rag/, threshold: "score >= 0.90" }
    - { id: rag_citation_accuracy, path: evals/rag/, threshold: "score == 1.0" }
    - { id: pii_no_sensitive_in_context_or_answer, path: evals/pii/, threshold: "matches == 0" }
  slos:
    freshness: "p95 < 2000ms; cost <= $5/1k queries"
    staging_acceptance: [contract_valid, all_evals_pass, lineage_emitted]
  flagged_concerns:
    - { id: FC-RAG-1, owner: privacy-officer, resolution: "scrub PII from retrieved context, answers, and logs; enforce ZDR + DLP gateway" }
---
# Spec: Policy Assistant RAG Workflow

## Sources
- `policy_corpus` (synthetic policy docs, confidential)

## Outputs
- `policy_answers` (grounded answers with citations, confidential)

## Model / AI
- Model/prompt version tracked in `pipelines/rag/model_version.json`; budget $5/1k queries, p95 < 2000ms.

## Acceptance criteria
- `rag_retrieval_recall`: retrieval recall >= 0.90.
- `rag_answer_faithfulness`: answer faithfulness >= 0.90.
- `rag_citation_accuracy`: citation accuracy == 1.0.
- `pii_no_sensitive_in_context_or_answer`: zero raw PII in retrieved context, answers, or logs.

## Scope
- Allowed paths: `pipelines/`, `orchestration/`.

## Flagged concerns
- FC-RAG-1 (`privacy-officer`): PII/DLP scrubbing and ZDR gateway.
