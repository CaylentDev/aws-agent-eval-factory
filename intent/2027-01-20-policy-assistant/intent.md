# Intent: Internal Policy Assistant RAG Workflow (2027-01-20)

## Problem
Claims reviewers need fast, grounded answers to health policy questions with verifiable citations and zero PII leakage.

## Proposed outcome
A staging-deployed `rag-agent` workflow answering policy queries with >= 0.90 retrieval recall, >= 0.90 faithfulness, and 1.0 citation accuracy.

## Affected users and systems
- Claims operations reviewers
- `factory-policy-assistant`

## Constraints
- Data classification ceiling: `confidential`; ZDR + DLP model gateway mandatory; synthetic staging fixtures only.

## Open questions
- None.
