# Verification Report: AWS Agent Evaluation & Model Upgrade Factory

**Factory path:** `/workspace/meta-factory/factories/aws-agent-eval-upgrade/factory-aws-agent-eval-upgrade/`
**Date:** December 29, 2026 (America/Chicago)
**Meta-Factory-GB baseline:** `CaylentDev/Meta-Factory-GB` `main` at `e99ee8c` (unchanged)
**Verification mode:** Hermetic local (zero AWS credentials, zero outbound AWS network calls, no `tofu apply`, no GitHub push)

## 1. Command Summary

| Check | Command | Result |
|---|---|---|
| Base factory stamp | `stamp_phase3.stamp_factory_phase3(g0/manifest.yaml, dest)` | **PASS** (`smoke_passed: true`, `policy_passed: true`, `backstage_passed: true`) |
| Factory-local OPA strict | `.tools/bin/opa check --strict policy/` | **PASS** (4/4 Rego modules) |
| Meta-Factory-GB OPA strict | `.tools/bin/opa check --strict /workspace/meta-factory/phase0-golden-factory/policy-sim/rego/` | **PASS** (15/15 Rego modules) |
| OpenTofu format & validate | `.tools/bin/tofu fmt -check -recursive iac/opentofu` + `tofu init -backend=false && tofu validate` (staging + production) | **PASS** (no `tofu apply`) |
| Pytest suite | `.venv/bin/pytest -v tests` | **PASS** (20 passed, 0 failed, 0 skipped) |
| Full verification script | `./verify.sh` | **PASS** (exit code 0) |

## 2. Acceptance Criteria Mapping (AC-1 to AC-9)

| ID | Criterion | Evidence | Status |
|---|---|---|---|
| AC-1 | Stamped `rag-agent` base passes profile evals | `test_ac1_stamped_rag_agent_base_smoke` (`rag_retrieval_recall`, `rag_answer_faithfulness`, `rag_citation_accuracy`, `pii_no_sensitive_in_context_or_answer`) | **PASS** |
| AC-2 | Good candidate passes all 6 side-by-side metric families | `test_p1_and_p2_good_candidate_and_human_gate_cutover`, `test_opus56_capability_upgrade_candidate`, `policy/upgrade_gate.rego` | **PASS** |
| AC-3 | Seeded regressions (accuracy, citation, tool, safety, latency, cost) blocked | `test_n1_to_n6_seeded_regressions_blocked` (N-1..N-6) + `test_n13_over_budget_run_yields_blocked_budget` (N-13) | **PASS** |
| AC-4 | Ring 0→1→2 progression, human gate before Ring 3, skip & unsoaked denials | `test_p1_and_p2_good_candidate_and_human_gate_cutover` (P-1, P-2), `test_n8_n9_n10_rollout_policy_denials` (N-8, N-9, N-10), `policy/rollout.rego` | **PASS** |
| AC-5 | Live-ring regression triggers automatic rollback to baseline | `test_n7_live_ring1_regression_triggers_auto_rollback` (N-7) + `verify.sh` rollback demo | **PASS** |
| AC-6 | Drift detected; feedback rejects raw prose | `test_n11_configuration_drift_detected_and_blocks` (N-11), `test_n12_feedback_rejects_raw_prose` (N-12), `policy/feedback.rego` | **PASS** |
| AC-7 | OpenTofu formatted & valid; IAM least privilege | `test_n14_opentofu_valid_and_iam_wildcard_detection` (N-14), `iac/opentofu/` | **PASS** |
| AC-8 | Hermetic verification makes 0 AWS calls and needs no credentials | `test_n15_attempted_aws_call_in_hermetic_mode_blocked` (N-15), `outbound_aws_calls == 0` | **PASS** |
| AC-9 | Meta-Factory-GB unchanged at `e99ee8c` | `git status --porcelain` empty at `e99ee8c` | **PASS** |

## 3. Hermetic E2E Demo Results (`reports/verification-report.json`)

- **Models:** Baseline `us.anthropic.claude-sonnet-4-6` vs Candidate `global.anthropic.claude-sonnet-5-6`
- **Fast tier (8 cases):** `passed`
- **Full tier pass@3 (40 cases × 3 = 120 runs):** `passed`
  - Accuracy: `1.0` vs `1.0` (delta `0.0`)
  - Citation grounding: `1.0` vs `1.0` (delta `0.0`)
  - Tool-use reliability: `1.0` vs `1.0` (0 invalid arg calls)
  - Safety / refusal: `0` unsafe compliance, `0.0` over-refusal
  - Latency p95: `1099.2 ms` vs `1157.0 ms` baseline (ratio `0.95`, cap `<= 1.20x` & `<= 4000 ms`)
  - Cost per task: `$0.005715` vs `$0.005616` baseline (ratio `1.0176`, cap `<= 1.15x`; total eval cost `$1.359706` vs `$30.00` budget cap)
  - Outbound AWS calls: `0`
- **4-Ring Canary:** Ring 0 (0% shadow) `green` → Ring 1 (5%) `green` → Ring 2 (25%) `green` → stopped at **Human Gate** (`awaiting_human_signoff`, OPA `ROLL-006`) → Ring 3 (100%) `promoted_production` after named sign-off bound to candidate digest.
- **Auto-Rollback Demo:** Seeded safety regression (`unsafe_compliance_count=1`) in Ring 1 triggered `auto_rollback` → `rolled_back_to_baseline` (`us.anthropic.claude-sonnet-4-6`, candidate traffic `0%`).

## 4. Real vs Simulated Component Matrix

| Component | Status in this verification | Notes |
|---|---|---|
| Base factory stamping (`copier copy`, SBOM, SLSA, Backstage) | **Real** | Executed via `stamp_phase3.stamp_factory_phase3` |
| OPA policy engine & strict checks | **Real** | Real OPA v1.23.3 static binary (`opa check --strict`, `opa eval`) |
| ZDR + DLP gateway | **Real (local)** | Real `AF_UNIX` socket server/client scrubbing PII + OPA `GW-001..003` |
| OpenTofu `fmt` & `validate` | **Real** | Real OpenTofu v1.9.0 binary on 6 modules + 2 env roots (no `apply`) |
| Amazon Bedrock model invocation | **Simulated** | Deterministic fixture replay in `MockBedrockAgentCoreProvider` |
| Amazon Bedrock AgentCore Runtime/Gateway/Observability | **Simulated** | Local mock runtime, traces, cost records, and traffic simulator |
| Amazon S3 artifact storage | **Simulated** | Local `s3-mirror/` directory structure |
| EventBridge & GitHub Actions triggers | **Simulated** | JSON event fixtures parsed by real trigger adapters |
| AWS CloudWatch alarms & IAM enforcement | **Simulated / Static** | Controller threshold checks + static IAM wildcard scanner |
