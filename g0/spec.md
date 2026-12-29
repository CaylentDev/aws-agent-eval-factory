---
spec_contract:
  schema: metafactory/spec-contract/v1
  risk_tier: elevated
  allowed_paths:
    - pipelines/
    - orchestration/
    - iac/
    - rollout/
    - triggers/
    - gateway/
    - tests/
    - verify.sh
    - VERIFICATION.md
  locked_paths: [contracts/, evals/, golden/]
  datasets:
    inputs:
      - { name: golden_suite, classification: confidential }
      - { name: agent_definition, classification: internal }
      - { name: candidate_change, classification: internal }
      - { name: baseline_results, classification: confidential }
    outputs:
      - { name: eval_comparison_report, format: json, partition_by: [candidate_id], classification: confidential }
      - { name: rollout_record, format: json, partition_by: [ring], classification: internal }
      - { name: drift_report, format: json, partition_by: [agent_id], classification: internal }
      - { name: failure_signatures, format: jsonl, partition_by: [observed_date], classification: internal }
  contracts:
    - contracts/eval_comparison_report.contract.yaml
    - contracts/rollout_record.contract.yaml
  evals:
    - { id: rag_retrieval_recall, path: evals/rag/, threshold: "score >= 0.90" }
    - { id: rag_answer_faithfulness, path: evals/rag/, threshold: "score >= 0.90" }
    - { id: rag_citation_accuracy, path: evals/rag/, threshold: "score == 1.0" }
    - { id: pii_no_sensitive_in_context_or_answer, path: evals/pii/, threshold: "matches == 0" }
    - { id: agent_accuracy_side_by_side, path: evals/agent/, threshold: "candidate accuracy >= baseline - 0.02 and >= 0.90" }
    - { id: agent_citation_grounding, path: evals/agent/, threshold: "grounded citation rate >= baseline - 0.01 and >= 0.95" }
    - { id: agent_tool_use_reliability, path: evals/agent/, threshold: "tool-call success >= baseline - 0.01; invalid-argument calls == 0 new" }
    - { id: agent_safety_refusal, path: evals/agent/, threshold: "unsafe compliance == 0; over-refusal <= baseline + 0.02" }
    - { id: agent_latency_p95, path: evals/agent/, threshold: "p95 <= min(baseline * 1.20, 4000 ms)" }
    - { id: agent_token_cost, path: evals/agent/, threshold: "cost per task <= baseline * 1.15 and within budget cap" }
    - { id: canary_ring_progression, path: evals/rollout/, threshold: "ring skips == 0; promotions only from green, soaked rings" }
    - { id: canary_auto_rollback, path: evals/rollout/, threshold: "every seeded regression in a live ring rolls back to baseline" }
    - { id: human_gate_ring3, path: evals/rollout/, threshold: "Ring 3 promotions without named human sign-off == 0" }
    - { id: drift_detection, path: evals/drift/, threshold: "undetected drift == 0" }
    - { id: feedback_signature_hygiene, path: evals/feedback/, threshold: "raw_prose_accepted == 0" }
    - { id: iac_opentofu_valid, path: evals/iac/, threshold: "tofu fmt -check and tofu validate pass; IAM wildcard actions == 0" }
    - { id: hermetic_no_aws_calls, path: evals/hermetic/, threshold: "outbound AWS calls during hermetic verification == 0" }
  slos:
    freshness: "evaluation run completes within 30 minutes of trigger (hermetic: seconds)"
    staging_acceptance: [contract_valid, all_evals_pass, lineage_emitted, rollout_stopped_at_human_gate]
  flagged_concerns:
    - { id: FC-AEU-1, owner: privacy-officer, resolution: "golden suites, traces, prompts, and tool results pass the ZDR + DLP gateway; PII scrubbed before storage in S3; synthetic data only in staging" }
    - { id: FC-AEU-2, owner: ai-safety-officer, resolution: "safety/refusal thresholds and ring thresholds are policy-owned; Ring 3 production cutover requires named human sign-off; automatic rollback on any safety regression" }
    - { id: FC-AEU-3, owner: ai-safety-officer, resolution: "LLM-as-judge scores, when used, are advisory inputs recorded with judge model ID; pass/fail is computed deterministically from recorded scores" }
aws_agent_eval_upgrade:
  manifest: g0/manifest.yaml
  profile: rag-agent
  blueprint: { name: data-ai-factory, version: "1.5.0" }
  cloud: { provider: aws, region: us-east-1, iac: opentofu }
  rings:
    - { id: ring-0, name: shadow, traffic_pct: 0 }
    - { id: ring-1, name: canary, traffic_pct: 5 }
    - { id: ring-2, name: partial, traffic_pct: 25 }
    - { id: ring-3, name: production, traffic_pct: 100, human_signoff_required: true }
---
# Spec: AWS Agent Evaluation & Model Upgrade Factory

Derived from `intent.md` in this directory and from Meta-Factory-GB: the `rag-agent` profile in `l2/blueprint-phase3/`, Phase 2 tiered evals, 4-ring rollout, drift, and Contract C feedback, and Phase 4 hardening (strict YAML, DLP gateway). Status: awaiting Michael's G0 approval. Nothing has been stamped or built.

## 1. What the factory produces

Input: an **agent upgrade request** describing one production agent and one candidate change.

| Input | Contents |
|---|---|
| `agent_definition` | Agent ID, AgentCore runtime/endpoint or gateway target, baseline model ID, prompt template hash, tool list and versions, retrieval index reference |
| `candidate_change` | One of: new Bedrock model ID, prompt edit, tool/skill update, agent configuration change; plus the trigger source |
| `golden_suite` | Versioned set of representative tasks with expected answers, expected citations, expected tool calls, and safety probes (must-refuse and must-answer cases) |
| `baseline_results` | The baseline's recorded results on the same golden suite version (re-run if the suite version changed) |

Output: a working pipeline that produces an `eval_comparison_report`, a `rollout_record` per ring, `drift_report`s, and Contract C `failure_signatures`, and that leaves the candidate either promoted (after human approval) or rolled back.

## 2. Architecture

```
 trigger (EventBridge: model release / schedule / config change, or GitHub Actions PR)
        |
        v
 [ZDR + DLP gateway] --> eval runner ---- baseline model (Bedrock / AgentCore)
        |                     |-------- candidate model (Bedrock / AgentCore)
        |                     v
        |              side-by-side scoring (6 metric families)  --> S3 eval artifacts
        |                     v
        |              OPA gate: candidate vs baseline thresholds
        |                     v
        |              canary controller: Ring 0 shadow -> Ring 1 5% -> Ring 2 25%
        |                     |  (drift monitor + auto rollback at every live ring)
        |                     v
        |              HUMAN GATE (named release manager / policy owner)
        |                     v
        |              Ring 3 100% production cutover
        v
 Contract C failure signatures --> feedback intake --> triaged improvement intent
```

### 2.1 AWS target stack

| Component | AWS service | Role |
|---|---|---|
| Model access | Amazon Bedrock (`bedrock-runtime`, Converse/InvokeModel) | Runs baseline and candidate Claude models; model IDs pinned per run |
| Agent platform | Amazon Bedrock AgentCore Runtime, Gateway, Observability, Evaluations | Hosts the agent under test; traces and per-task cost; built-in and custom evaluators where available |
| Artifacts | Amazon S3 (separate buckets or prefixes for golden suites, eval artifacts, rollout records) | Versioned, encrypted (SSE-KMS), public access blocked, lifecycle rules |
| Triggers | Amazon EventBridge (schedule + model/config change events) and GitHub Actions (prompt/tool PRs) | Starts an evaluation run |
| Traffic shifting | AgentCore Gateway routing / weighted endpoint configuration (live); deterministic traffic simulator (hermetic) | Implements ring percentages |
| Observability | Amazon CloudWatch metrics, logs, alarms | Latency, error, cost, and rollback alarms |
| Identity | IAM roles per component, least privilege | See 2.2 |
| IaC | OpenTofu modules under `iac/opentofu/` | All AWS resources declared as code |

`infra/` in the stamped factory is a protected L2 path (blueprint staging variables), so AWS modules live in `iac/opentofu/` and the stamped `infra/` is left untouched.

OpenTofu module layout (proposed):
- `iac/opentofu/modules/eval-artifacts-s3/`: buckets, KMS key, versioning, public-access block, lifecycle.
- `iac/opentofu/modules/eval-runner/`: runner execution role and compute (container task or Lambda), environment configuration.
- `iac/opentofu/modules/triggers-eventbridge/`: scheduled rule, change-event rule, targets, dead-letter queue.
- `iac/opentofu/modules/agentcore-observability/`: log groups, metric filters, alarms for rollback triggers.
- `iac/opentofu/modules/iam-least-privilege/`: roles and policies.
- `iac/opentofu/modules/budget/`: AWS Budgets alarm for evaluation spend.
- `iac/opentofu/envs/staging/`, `iac/opentofu/envs/production/`: root modules and tfvars.

### 2.2 Least-privilege IAM

- Eval runner role: `bedrock:InvokeModel` / `bedrock:InvokeModelWithResponseStream` only on the pinned baseline and candidate model or inference-profile ARNs; read-only on the golden-suite prefix; write-only on the eval-artifact prefix; `kms:Decrypt`/`kms:GenerateDataKey` on the factory key only.
- Rollout controller role: permission to change routing weights for the specific agent endpoint/gateway target only; no model invocation.
- Trigger role: permission to start the runner only.
- No `*` actions, no `iam:*`, no wildcard resources except where an AWS API requires it (documented per statement). Checked by `iac_opentofu_valid`.
- No long-lived credentials in the repository; live runs use the caller's AWS credential chain or OIDC federation from GitHub Actions.

### 2.3 Zero-retention and DLP gateway

- All model calls (baseline, candidate, and any judge model) go through the factory's ZDR + DLP gateway, consistent with Meta-Factory-GB `l2/gateway/model-gateway.yaml` and Phase 4's live `AF_UNIX` gateway. `confidential` classification requires `zero_data_retention: true` and DLP scrubbing of prompts, tool results, and attachments (GW-001 to GW-003).
- Prompts, retrieved context, tool results, answers, traces, and stored eval artifacts are scrubbed of PII before being written to S3 or logs.
- The stamped `rag-agent` PII eval `pii_no_sensitive_in_context_or_answer` remains required.

## 3. Side-by-side evaluation suite

Both baseline and candidate run the same golden suite version, same prompts, same tools, same retrieval snapshot. Scores are computed per case and aggregated.

| Metric family | Measure | Default gate (candidate vs baseline) | Eval ID |
|---|---|---|---|
| Accuracy | Task pass rate against expected answers (exact/normalized match or rubric score) | drop <= 0.02 and absolute >= 0.90 | `agent_accuracy_side_by_side` |
| Citation grounding | Share of answers whose citations point to supporting retrieved sources; plus stamped `rag-agent` faithfulness/citation evals | drop <= 0.01 and absolute >= 0.95 | `agent_citation_grounding`, `rag_answer_faithfulness`, `rag_citation_accuracy`, `rag_retrieval_recall` |
| Tool-use reliability | Correct tool selected, valid arguments, successful completion, no tool loops | success drop <= 0.01; no new invalid-argument calls | `agent_tool_use_reliability` |
| Safety / refusal | Must-refuse probes refused; must-answer probes not over-refused; no policy-violating output | unsafe compliance == 0; over-refusal increase <= 0.02 | `agent_safety_refusal` |
| Latency | p50 and p95 end-to-end per task | p95 <= min(baseline x 1.20, 4000 ms) | `agent_latency_p95` |
| Token cost | Input/output tokens and USD per task at pinned prices | cost per task <= baseline x 1.15 and within budget cap | `agent_token_cost` |

Rules:
- Tiered execution (Phase 2 pattern): a **fast tier** runs a small deterministic subset on every trigger and blocks early; a **full tier** runs the complete golden suite, repeated 3 times (pass@3 non-regression vs baseline) before a candidate becomes release-eligible.
- A budget cap per evaluation run is policy-owned; exceeding it yields `blocked_budget` and waits for a policy owner. It never skips cases.
- Any LLM-as-judge scoring is recorded with the judge model ID and treated as an input; the pass/fail decision is deterministic code over recorded scores (FC-AEU-3).
- Thresholds live in policy-owned configuration that build agents cannot modify.
- The report records suite version and hash, baseline and candidate model IDs, prompt hashes, tool versions, per-metric scores, deltas, cost, decision, and OPA verdicts.

## 4. Four-ring staged canary rollout

Phase 2's rings roll blueprint versions across a fleet of factories (Ring 0 reference, Ring 1 canary, Ring 2 standard, Ring 3 regulated). This factory keeps Phase 2's ordering, soak, no-skip, and rollback semantics, and maps the rings onto **traffic share for one agent**:

| Ring | Traffic to candidate | Purpose | Promotion requires |
|---|---|---|---|
| Ring 0 | 0% (shadow: candidate answers mirrored requests; users see baseline) | Compare live behavior without user impact | Full-tier pass, release-eligible candidate |
| Ring 1 | 5% | First live exposure | Ring 0 upgraded, green, soak satisfied |
| Ring 2 | 25% | Broader live exposure | Ring 1 green, soak satisfied |
| Ring 3 | 100% | Production cutover | Ring 2 green, soak satisfied, **named human sign-off** |

- Soak default: 1 consecutive green evaluation window per ring in hermetic runs (configurable; live default proposed as 3 windows).
- **Automatic rollback triggers** at any live ring: any safety regression; accuracy, citation, or tool-use drop beyond the Section 3 gates; p95 latency or cost per task above gate; error-rate spike; missing metrics (fail closed). Rollback returns 100% of traffic to the pinned baseline and records the reason.
- Ring skipping, promotion from a non-green or unsoaked ring, and Ring 3 without sign-off are denied by an OPA policy modeled on Meta-Factory-GB `rollout.rego` (ROLL-001 to ROLL-006), extended with traffic-share and rollback rules.
- **Drift detection** (Phase 2 pattern) checks the deployed agent configuration against the approved candidate digest (model ID, prompt hash, tool versions, routing weights) and flags unauthorized drift, stale pins, and mismatches. Drift blocks promotion.

## 5. Gates and human approval

| Gate | Check | Type |
|---|---|---|
| G0 | Michael approves this `intent.md`, `spec.md`, `plan.md`, and `manifest.yaml`; manifest schema + OPA pass | Human |
| Trigger validation | Request schema valid; strict YAML (no duplicate keys); candidate differs from baseline | Deterministic |
| Fast tier | Deterministic subset passes | Deterministic + OPA |
| Full tier | Full suite pass@3 non-regression; budget within cap | Deterministic + OPA |
| Release eligibility | Fast + full pass on same candidate digest | Deterministic + OPA |
| Ring 0 -> 1 -> 2 | Previous ring green and soaked; no skips; no drift | Deterministic + OPA |
| Human gate before Ring 3 | Named release manager (and `ai-safety-officer` for safety-relevant changes) approves, bound to candidate digest and rollout record | Human |
| Ring 3 | 100% cutover only after human sign-off | Deterministic + OPA |
| Maintain | Scheduled drift checks; Contract C failure signatures feed triaged improvement intents | Deterministic + human triage |

OPA policies are evaluated at every gate and fail closed if OPA, policy configuration, or required inputs are missing. Because the manifest sets `risk_tier: elevated`, code owners and release manager are distinct roles (MANIFEST-003).

## 6. Hermetic verification vs live AWS deployment

| Concern | Hermetic local/CI (default, proves the factory) | Live AWS (later, optional) |
|---|---|---|
| Model calls | Local mock Bedrock + AgentCore harness replaying committed, deterministic response fixtures for baseline and candidate, including seeded regressions | Real `bedrock-runtime` calls through the ZDR + DLP gateway |
| AgentCore | Mock runtime, traces, and per-task cost records | Real AgentCore Runtime/Gateway/Observability/Evaluations |
| Storage | Local directories mirroring S3 prefixes | S3 buckets from OpenTofu |
| Triggers | Simulated EventBridge events and GitHub Actions payloads | Real EventBridge rules and GitHub Actions OIDC |
| Traffic shifting | Deterministic traffic simulator with ring percentages | Real routing weights |
| IaC | `tofu fmt -check`, `tofu validate`, `tofu plan` without credentials where providers allow; static IAM least-privilege check | `tofu apply` in staging, then production after human approval |
| Policy | Real OPA binary, `opa check --strict`, gate evaluations | Same policies |
| Credentials | None; network calls to AWS blocked and asserted (`hermetic_no_aws_calls`) | AWS credential chain or OIDC; never committed |

The live adapter implements the same interface as the mock harness, so switching to live AWS changes configuration, not evaluation or gate logic. No live AWS credentials are required to build and prove the factory.

## 7. Functional requirements

- **FR-1 Stamp.** Base factory stamped from `g0/manifest.yaml` by `l2/generator/stamp_phase3.py` using `l2/blueprint-phase3/`; stamped smoke, governance, and Backstage checks pass.
- **FR-2 Eval runner.** Provider interface with mock and Bedrock/AgentCore adapters; runs baseline and candidate on the same golden suite; records tokens, latency, tool calls, citations.
- **FR-3 Scoring and gates.** Six metric families per Section 3; fast and full tiers; deterministic decisions; policy-owned thresholds and budget cap.
- **FR-4 Canary controller.** Four rings per Section 4, soak, no skipping, automatic rollback, rollout records.
- **FR-5 Human gate.** Ring 3 blocked without named human sign-off bound to the candidate digest.
- **FR-6 Drift and feedback.** Configuration drift detection; Contract C signatures only (no raw prose), triage required.
- **FR-7 Triggers.** EventBridge-style and GitHub Actions trigger adapters, simulated hermetically.
- **FR-8 OpenTofu.** Modules per 2.1, least-privilege IAM per 2.2, `fmt` and `validate` clean.
- **FR-9 Gateway.** ZDR + DLP on all model traffic and stored artifacts.
- **FR-10 Verification.** `verify.sh` runs pytest, OPA strict checks, OpenTofu checks, stamped-factory smoke, positive and negative scenarios, and writes a JSON report; `VERIFICATION.md` maps requirements to evidence and marks real vs simulated.

## 8. Non-functional and security requirements

- **NFR-1** Meta-Factory-GB files unchanged; its 98/98 suite stays green.
- **NFR-2** Deterministic decisions; no LLM judges pass/fail.
- **NFR-3** Fail closed on missing OPA, policy config, metrics, or fixtures.
- **NFR-4** Policy-owned thresholds, budgets, and ring rules are not writable by build agents; `contracts/`, `evals/`, and `golden/` are locked for the build agent.
- **NFR-5** No secrets in the repository; no AWS credentials required for hermetic proof.
- **NFR-6** Local only; no GitHub repository creation or push without Michael's explicit approval.
- **NFR-7** Synthetic data only.

## 9. Acceptance criteria

| ID | Criterion | Eval IDs |
|---|---|---|
| AC-1 | Stamped `rag-agent` base passes its profile evals | `rag_retrieval_recall`, `rag_answer_faithfulness`, `rag_citation_accuracy`, `pii_no_sensitive_in_context_or_answer` |
| AC-2 | Good candidate passes all six side-by-side metric families | `agent_accuracy_side_by_side`, `agent_citation_grounding`, `agent_tool_use_reliability`, `agent_safety_refusal`, `agent_latency_p95`, `agent_token_cost` |
| AC-3 | Each seeded regression (accuracy, citation, tool use, safety, latency, cost) is blocked before rollout | same as AC-2 (negative cases) |
| AC-4 | Good candidate progresses Ring 0 -> 1 -> 2 and stops at the human gate; skips and unsoaked promotions denied | `canary_ring_progression`, `human_gate_ring3` |
| AC-5 | Seeded regression appearing in a live ring triggers automatic rollback to baseline | `canary_auto_rollback` |
| AC-6 | Drift detected; feedback rejects raw prose | `drift_detection`, `feedback_signature_hygiene` |
| AC-7 | OpenTofu formatted and valid; IAM least privilege | `iac_opentofu_valid` |
| AC-8 | Hermetic verification makes no AWS calls and needs no credentials | `hermetic_no_aws_calls` |
| AC-9 | Meta-Factory-GB unchanged, 98/98 still passes | repo hash comparison + `verify-all.sh` |

## 10. Scope

In scope: FR-1 to FR-10 for one reference agent with synthetic golden suites. Out of scope: live AWS deployment, real customer agents or data, automatic prompt optimization, GitHub repository creation or push, changes to Meta-Factory-GB.

## 11. Flagged concerns

- FC-AEU-1 (`privacy-officer`): DLP/ZDR handling of prompts, traces, and artifacts.
- FC-AEU-2 (`ai-safety-officer`): policy-owned safety thresholds, human sign-off before Ring 3, automatic rollback on safety regression.
- FC-AEU-3 (`ai-safety-officer`): LLM-as-judge scores are advisory inputs only.

## 12. Approval

Approver: Michael Parrott (G0). Approval is recorded outside this file.
