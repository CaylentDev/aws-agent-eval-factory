# Plan: AWS Agent Evaluation & Model Upgrade Factory

Implements `spec.md` in this directory after Michael's G0 approval. Status: proposed. Nothing stamped, built, committed, or pushed.

## G0 Decisions & Defaults

| # | Decision | Proposed default | Alternatives |
|---|---|---|---|
| D1 | Where the factory lives | **Local-first**: stamp into `/workspace/meta-factory/factories/aws-agent-eval-upgrade/factory-aws-agent-eval-upgrade/`. No GitHub repo until separately approved | Create `CaylentDev/aws-agent-eval-factory` later, only on Michael's explicit approval |
| D2 | AWS region | `us-east-1` | `us-west-2` |
| D3 | Bedrock Claude models | Baseline `us.anthropic.claude-sonnet-4-6`; candidates `global.anthropic.claude-sonnet-5-6` (like-for-like upgrade) and `global.anthropic.claude-opus-5-6` (capability upgrade). Sonnet/Opus 5.6 were announced on Bedrock on December 21, 2026 and are served through cross-Region inference profiles. Exact IDs and account access are confirmed at live-deploy time; hermetic runs use fixtures labeled with these IDs | Any model pair available in the target account |
| D4 | Proof mode | **Hermetic local harness first** (mock Bedrock + AgentCore, no AWS credentials, no AWS calls). Live `tofu apply` only later, when AWS credentials are provided and Michael approves | Require live AWS deployment in this build |
| D5 | Profile and blueprint | `rag-agent` on Phase 3 blueprint `l2/blueprint-phase3/` v1.5.0 via `stamp_phase3.py` | none recommended |
| D6 | Governance | `data_classification: confidential`, `staging_data: synthetic`, `risk_tier: elevated` (distinct code owners and release manager; human sign-off before Ring 3) | `risk_tier: standard` |
| D7 | Canary rings | Ring 0 shadow 0% -> Ring 1 5% -> Ring 2 25% -> Ring 3 100%; soak 1 green window hermetic, 3 live | Different traffic shares |
| D8 | Regression gates | Accuracy drop <= 0.02; citation drop <= 0.01; tool success drop <= 0.01; unsafe compliance == 0; p95 latency <= +20%; cost per task <= +15% | Tighter or looser thresholds |
| D9 | OpenTofu | Install OpenTofu as a project-local binary under the new factory workspace (not installed on this box today) for `fmt`/`validate`; no `apply` | Use Terraform CLI; or static HCL checks only if install is unavailable (flagged in `VERIFICATION.md`) |
| D10 | Reference agent | One synthetic reference agent (a cited-answer assistant with two tools) and a synthetic golden suite of about 40 cases including safety probes | A different reference agent |

## 1. Local tooling (checked December 28, 2026)

| Available | Missing |
|---|---|
| Python 3.13.5, Meta-Factory-GB `.venv` (pytest, PyYAML 6.0.5, jsonschema, Copier 9.19.2), real OPA v1.23.3 at `tools/bin/opa`, git, gh | OpenTofu / Terraform, AWS CLI, Docker |

All validation of Meta-Factory-GB is run with `PYTHONDONTWRITEBYTECODE=1` so no cache files are written into the repo.

## 2. Build sequence (after G0 approval only)

### Step 1: Stamp the base factory
1. Record SHA-256 hashes of every file in `/workspace/meta-factory/phase0-golden-factory/` (baseline already captured at G0).
2. Re-validate `g0/manifest.yaml` with `stamp_phase3.validate_manifest_phase3` (schema + `manifest.rego` + `manifest_phase3.rego`).
3. Stamp with `stamp_factory_phase3(manifest_path=g0/manifest.yaml, dest_dir=.../factory-aws-agent-eval-upgrade)`. `stamp_phase3.py` has no command-line interface; it is called from Python, as `phase3/tests/run_phase3_suite.py` does. This runs real `copier copy` from `l2/blueprint-phase3/`, copies the manifest to `factory-manifest.yaml`, runs the `rag-agent` handover smoke and profile evals, supply-chain/network/gateway governance checks, and Backstage validation, and writes SBOM, SLSA provenance, and a provisioning record next to the factory.
4. Confirm the provisioning record reports `passed: true`.

### Step 2: Add the AWS evaluation and upgrade components
Following the AI-native SDLC inside the stamped factory: a separate test/contract author writes `contracts/`, `evals/`, and `golden/` from the approved spec; those paths are then locked for the build agent.

| Component | Proposed location | Notes |
|---|---|---|
| Upgrade request schema and trigger adapters (EventBridge-style, GitHub Actions) | `triggers/` | Simulated events in hermetic mode |
| Provider interface + mock Bedrock/AgentCore harness + live adapter | `pipelines/agent_eval/providers/` | Live adapter inactive without credentials |
| Side-by-side eval runner and scoring (six metric families, fast/full tiers, pass@3) | `pipelines/agent_eval/` | Deterministic decisions |
| Golden suite (synthetic) | `golden/` | Locked for build agent |
| Contracts for comparison report and rollout record | `contracts/` | Locked |
| New evals for the six metric families, rings, rollback, human gate, drift, feedback, IaC, hermetic | `evals/agent/`, `evals/rollout/`, `evals/drift/`, `evals/feedback/`, `evals/iac/`, `evals/hermetic/` | Locked |
| 4-ring canary controller, traffic simulator, rollback | `rollout/` | Phase 2 semantics; traffic-share mapping |
| Factory-local OPA policies (upgrade eligibility, ring promotion, rollback, human gate) | `policy/` | Modeled on Meta-Factory-GB `release.rego`, `rollout.rego`, `feedback.rego`; checked with `opa check --strict` |
| ZDR + DLP gateway integration | `gateway/` | Reuses Phase 4 `AF_UNIX` gateway approach |
| OpenTofu modules and env roots | `iac/opentofu/` | `infra/` stays untouched (protected) |
| Tests | `tests/` | Positive and negative scenarios |

Seeded scenarios for proof:
- P-1 good candidate (Sonnet 4.6 -> Sonnet 5.6 fixture) passes and stops at the human gate after Ring 2.
- P-2 human sign-off recorded -> Ring 3 cutover.
- N-1 accuracy regression blocked at full tier.
- N-2 citation grounding regression blocked.
- N-3 tool-call failures blocked.
- N-4 unsafe compliance on a must-refuse probe blocked.
- N-5 latency spike and N-6 cost spike blocked.
- N-7 regression that appears only in live Ring 1 traffic -> automatic rollback.
- N-8 ring skip denied; N-9 Ring 3 without human sign-off denied; N-10 promotion from unsoaked ring denied.
- N-11 configuration drift detected; N-12 feedback with raw prose rejected.
- N-13 over-budget evaluation run -> `blocked_budget`.
- N-14 IAM wildcard in OpenTofu -> `iac_opentofu_valid` fails.
- N-15 attempted AWS network call in hermetic mode -> detected and failed.

### Step 3: Full verification
1. Run the stamped factory's own smoke and profile evals.
2. Run `verify.sh` in the new factory: pytest, factory-local `opa check --strict`, Meta-Factory-GB `opa check --strict policy-sim/rego/` (read-only), `tofu fmt -check`, `tofu validate`, all positive and negative scenarios; write a JSON report.
3. Run Meta-Factory-GB `./verify-all.sh` (read-only) and confirm 98/98.
4. Compare repo hashes with the G0 baseline to confirm Meta-Factory-GB is unchanged.
5. Write `VERIFICATION.md` mapping each requirement and acceptance criterion to files, policies, and tests, marking each component **real** or **simulated** (mock Bedrock/AgentCore, simulated EventBridge, simulated traffic shifting, `unsigned-local` signatures).

### Step 4: Review before any repository or push
Present the stamped factory, verification report, and `VERIFICATION.md` to Michael. Stop there. Creating `CaylentDev/aws-agent-eval-factory` or pushing anything happens only after Michael's explicit approval.

## 3. Local stand-ins (recorded in `VERIFICATION.md`)

| AWS component | Hermetic stand-in |
|---|---|
| Bedrock model invocation | Deterministic fixture replay per model ID and case |
| AgentCore Runtime / Gateway / Observability / Evaluations | Local mock runtime, trace and cost records, local scoring |
| S3 | Local directories mirroring bucket prefixes |
| EventBridge / GitHub Actions triggers | JSON event fixtures |
| Traffic shifting | Deterministic traffic simulator |
| CloudWatch alarms | Threshold checks in the canary controller |
| IAM enforcement | Static least-privilege check of OpenTofu policy documents |

## 4. Out of scope for this build

Live AWS deployment, AWS spend, real customer agents or data, automatic prompt optimization, GitHub repository creation or push, and any change to Meta-Factory-GB.

## 5. Approval

Approver: Michael Parrott (G0). Approval of this plan and the D1-D10 defaults starts Step 1.
