# Intent: AWS Agent Evaluation & Model Upgrade Factory (Case #2)

| | |
|---|---|
| Level | First real software factory stamped by Meta-Factory-GB (L2 -> L1) |
| Profile | `rag-agent` (Phase 3 blueprint `l2/blueprint-phase3/` v1.5.0), extended with Phase 2 tiered evals, 4-ring canary rollout, drift detection, and Contract C feedback |
| Target | AWS: Amazon Bedrock + Amazon Bedrock AgentCore, S3, EventBridge, OpenTofu |
| G0 artifacts | `/workspace/meta-factory/factories/aws-agent-eval-upgrade/g0/` (`intent.md`, `spec.md`, `plan.md`, `manifest.yaml`) |
| Meta-Factory baseline | `CaylentDev/Meta-Factory-GB` `main` at `e99ee8c` (Phase 4; full suite 98/98, 15/15 Rego modules strict) |
| Methodology | Anthropic AI-native SDLC: Plan (`intent.md`) -> Design (`spec.md` + spec contract) -> Build (`plan.md`) -> Test -> Deploy -> Maintain. Human approves the spec (G0); the factory then runs autonomously through staging; a human gate protects production |
| Status | G0 checkpoint. Nothing stamped, built, committed, or pushed. Awaiting Michael's approval |
| Date | December 28, 2026 |
| Risk tier | `elevated` (a model upgrade changes production agent behavior), `data_classification: confidential`, `staging_data: synthetic` |

## Problem

Enterprises now run dozens of Claude agents in production on Amazon Bedrock and Bedrock AgentCore. The hard part is no longer building an agent; it is keeping it reliable, safe, and cost-efficient while the ground keeps moving:

- **New model releases.** Anthropic ships new Claude models on Bedrock regularly (for example Claude Opus 5.6 and Sonnet 5.6, announced on AWS on December 21, 2026), and older models are eventually retired. A model change can silently break tool calls, weaken citation grounding, change refusal behavior, or raise token cost.
- **Prompt, tool, and skill edits.** Routine changes by application teams can regress quality in ways that unit tests do not catch.
- **Manual re-testing does not scale.** Re-running every agent's evaluation suite by hand takes weeks, so teams either stay on aging models or upgrade blind and discover regressions in production.
- **Upgrades are all-or-nothing.** Without staged rollout and automatic rollback, a bad upgrade reaches 100% of traffic before anyone notices.

This is the operating problem behind managed services such as **Caylent AgentCare** (launched December 2, 2026 at AWS re:Invent): bring agents to a production standard with tracing, evaluations, and controls, then test each new model against the customer's own evaluations, manage upgrades, and tune prompts, tools, and skills for quality, latency, and cost.

## Proposed outcome

Stamp one software factory, `factory-aws-agent-eval-upgrade`, from Meta-Factory-GB. Given an agent's definition (model ID, prompts, tools, golden test suite, and thresholds), the factory builds and proves a working **agent evaluation and model upgrade pipeline** that:

1. **Triggers** on a new Bedrock model release signal, a scheduled drift check, or a change to a prompt, tool, or agent configuration.
2. **Evaluates side by side**: runs the candidate (new model, prompt, or tool version) and the current production baseline against the same golden suite, scoring accuracy, citation grounding, tool-use reliability, safety/refusal behavior, latency, and token cost.
3. **Gates deterministically**: OPA policy checks compare candidate-vs-baseline deltas against policy-owned thresholds; an LLM never decides pass/fail.
4. **Rolls out in four rings**: Ring 0 shadow (0% user traffic) -> Ring 1 (5%) -> Ring 2 (25%) -> Ring 3 (100%), with soak per ring and automatic rollback on quality, cost, latency, or safety drift.
5. **Stops for a human** before the production cutover (Ring 3), presenting a pass/fail report bound to the candidate digest.
6. **Feeds back**: failures emit Contract C deterministic failure signatures (no raw agent prose) that can open triaged improvement intents.

The factory is proven hermetically first (local mock Bedrock/AgentCore harness, no AWS credentials). The same OpenTofu modules are ready for a real `tofu apply` once AWS credentials are provided.

## Target users

- **AWS and Anthropic services partners** (for example Caylent, an AWS Premier Tier partner and Anthropic Preferred Services Partner) that run or maintain customers' production agents and need a repeatable, auditable upgrade engine per customer agent set.
- **Enterprise AI platform teams** operating multiple Claude agents on Bedrock/AgentCore who need safe, staged model upgrades and regression detection.
- **Michael Parrott / Breakthru Ventures**: approves G0 and reviews the evidence; potential demonstration asset for AWS/Anthropic partner conversations.

## Affected systems

- Meta-Factory-GB (`/workspace/meta-factory/phase0-golden-factory/`): read-only source of the blueprint, stamper, policies, and Phase 2 rollout/eval components. Not modified.
- New factory workspace: `/workspace/meta-factory/factories/aws-agent-eval-upgrade/`.
- AWS account (later, optional): Bedrock, AgentCore Runtime/Gateway/Observability/Evaluations, S3, EventBridge, IAM, CloudWatch. Not touched in this build.

## Scope

In scope:
- Stamping the base `rag-agent` factory from `manifest.yaml` with `stamp_phase3.py`.
- Bedrock/AgentCore evaluation runner with a hermetic mock harness and a live adapter.
- Side-by-side scoring across the six metric families, with a versioned golden suite.
- 4-ring canary controller with automatic rollback, reusing Phase 2 ring-ordering, soak, and no-skip semantics.
- Human gate before Ring 3 production cutover; OPA checks at every gate.
- OpenTofu modules for the AWS resources, least-privilege IAM, S3 artifact buckets, EventBridge rules, and budgets.
- Zero-retention + DLP handling of prompts, tool results, and eval artifacts.
- `verify.sh`, `VERIFICATION.md`, pytest, OPA strict checks, `tofu fmt`/`tofu validate`.

## Non-goals

- No live AWS deployment, no AWS credentials, and no spend in this build.
- No changes to Meta-Factory-GB itself (blueprint, policies, or phases).
- No building of the customer's agents; the factory evaluates and upgrades agents that already exist.
- No automatic prompt rewriting or tuning recommendations in v1 (AgentCore optimization recommendations can be a later phase).
- No GitHub repository creation or push without Michael's explicit approval.
- No production customer data; golden suites and traces are synthetic.
- No claim that the factory is a Caylent or Anthropic product; AgentCare is referenced only as the use-case pattern.

## Success criteria

1. `manifest.yaml` passes the Meta-Factory-GB manifest schema and OPA manifest policies (done at G0; see `plan.md`).
2. After G0 approval, the factory stamps cleanly from `stamp_phase3.py` (smoke, governance, Backstage checks pass).
3. A good candidate passes side-by-side evaluation and progresses Ring 0 -> 1 -> 2, then stops at the human gate before Ring 3.
4. Seeded bad candidates (accuracy drop, citation regression, tool-call failures, unsafe compliance, latency or cost spike) are blocked or rolled back automatically, with evidence.
5. Ring skipping, promotion while the previous ring is not green, and Ring 3 without human sign-off are rejected by OPA.
6. The full hermetic verification passes with no AWS credentials and no network calls to AWS; `VERIFICATION.md` marks each component real or simulated.
7. Meta-Factory-GB remains byte-for-byte unchanged and its 98/98 suite still passes.
8. Michael reviews the result before any repository creation or push.

## Open questions (defaults proposed in `plan.md`)

- Q1: Repository name and location: local-first, later `CaylentDev/aws-agent-eval-factory`?
- Q2: Baseline and candidate Claude models on Bedrock.
- Q3: Risk tier `elevated` (proposed) or `standard`.
- Q4: Canary traffic shares and soak requirements.
