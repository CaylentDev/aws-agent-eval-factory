# AWS Agent Evaluation & Model Upgrade Factory (`factory-aws-agent-eval-upgrade`)

Stamped from **Meta-Factory-GB** (`l2/blueprint-phase3/` v1.5.0, `rag-agent` profile) and extended with side-by-side Bedrock/AgentCore evaluation, 4-ring staged canary rollout, automatic rollback, ZDR+DLP `AF_UNIX` gateway, strict OPA policy gates, and OpenTofu IaC for AWS (`us-east-1`).

## Architecture

- **Triggers (`triggers/`)**: EventBridge (Bedrock model release, scheduled drift, config change) and GitHub Actions PR adapters with strict YAML parsing (duplicate keys rejected).
- **ZDR + DLP Gateway (`gateway/`)**: Local `AF_UNIX` socket gateway enforcing `zero_data_retention: true` and PII scrubbing (OPA `GW-001..003`).
- **Evaluation Runner (`pipelines/agent_eval/`)**: Provider interface with hermetic `MockBedrockAgentCoreProvider` (baseline `us.anthropic.claude-sonnet-4-6` vs candidates `global.anthropic.claude-sonnet-5-6` and `global.anthropic.claude-opus-5-6`) and guarded `LiveBedrockAgentCoreProvider`. Fast tier (8 cases) + Full tier (40 cases × 3 repetitions, pass@3) across 6 metric families.
- **4-Ring Staged Canary Controller (`rollout/`)**: Ring 0 (0% shadow) → Ring 1 (5%) → Ring 2 (25%) → Ring 3 (100% production). Enforces soak windows, no-skip ordering, drift detection, automatic rollback on live-ring regressions, named human sign-off before Ring 3, and Contract C deterministic failure signatures.
- **OPA Policies (`policy/`)**: 4 strict Rego v1 modules (`upgrade_gate.rego`, `rollout.rego`, `feedback.rego`, `gateway.rego`).
- **OpenTofu IaC (`iac/opentofu/`)**: 6 least-privilege AWS modules (`eval-artifacts-s3`, `iam-least-privilege`, `eval-runner`, `triggers-eventbridge`, `agentcore-observability`, `budget`) and `staging`/`production` root environments. Stamped protected `infra/` path is untouched.

## Quickstart (Hermetic Verification)

```bash
./verify.sh
```

### macOS setup (Apple Silicon or Intel)

```bash
brew install opa opentofu python@3.12
git clone https://github.com/CaylentDev/aws-agent-eval-factory.git
cd aws-agent-eval-factory
python3.12 -m venv .venv
.venv/bin/pip install pytest pyyaml jsonschema
./verify.sh
```

Tools are found in this order: `OPA_BIN` / `TOFU_BIN` environment variables, the repo's `.tools/bin/`, then your `PATH` (including Homebrew's `/opt/homebrew/bin`). The macOS system Python (3.9) is too old; use Python 3.12 or newer.

### Linux setup

Install Python 3.12+, [OPA](https://www.openpolicyagent.org/docs/latest/#running-opa) and [OpenTofu](https://opentofu.org/docs/intro/install/) on your `PATH` (or drop the binaries in `.tools/bin/`), create `.venv` as above, and run `./verify.sh`.

Requires no AWS credentials and makes zero outbound AWS calls. See `VERIFICATION.md` for full requirement-to-evidence mapping and real-vs-simulated status.
