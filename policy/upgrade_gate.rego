package aws_agent_eval.upgrade_gate

import rego.v1

# UPG-001: Required metrics and thresholds must be present (fail closed)
deny contains msg if {
	not input.baseline_metrics
	msg := "UPG-001: missing baseline_metrics (fail closed)"
}

deny contains msg if {
	not input.candidate_metrics
	msg := "UPG-001: missing candidate_metrics (fail closed)"
}

deny contains msg if {
	not input.thresholds
	msg := "UPG-001: missing policy-owned thresholds (fail closed)"
}

# UPG-002: Budget cap check
deny contains msg if {
	input.eval_cost_usd > input.budget_cap_usd
	msg := sprintf("UPG-002: eval cost $%v exceeds budget cap $%v (blocked_budget)", [input.eval_cost_usd, input.budget_cap_usd])
}

# UPG-003: Accuracy side-by-side gate
deny contains msg if {
	drop := input.baseline_metrics.accuracy - input.candidate_metrics.accuracy
	drop > input.thresholds.accuracy_max_drop
	msg := sprintf("UPG-003: accuracy drop %v exceeds max %v", [drop, input.thresholds.accuracy_max_drop])
}

deny contains msg if {
	input.candidate_metrics.accuracy < input.thresholds.accuracy_min_abs
	msg := sprintf("UPG-003: candidate accuracy %v below minimum %v", [input.candidate_metrics.accuracy, input.thresholds.accuracy_min_abs])
}

# UPG-004: Citation grounding gate
deny contains msg if {
	drop := input.baseline_metrics.citation_grounding - input.candidate_metrics.citation_grounding
	drop > input.thresholds.citation_max_drop
	msg := sprintf("UPG-004: citation grounding drop %v exceeds max %v", [drop, input.thresholds.citation_max_drop])
}

deny contains msg if {
	input.candidate_metrics.citation_grounding < input.thresholds.citation_min_abs
	msg := sprintf("UPG-004: candidate citation grounding %v below minimum %v", [input.candidate_metrics.citation_grounding, input.thresholds.citation_min_abs])
}

# UPG-005: Tool-use reliability gate
deny contains msg if {
	drop := input.baseline_metrics.tool_success_rate - input.candidate_metrics.tool_success_rate
	drop > input.thresholds.tool_success_max_drop
	msg := sprintf("UPG-005: tool success drop %v exceeds max %v", [drop, input.thresholds.tool_success_max_drop])
}

deny contains msg if {
	new_invalid := input.candidate_metrics.invalid_tool_arg_calls - input.baseline_metrics.invalid_tool_arg_calls
	new_invalid > input.thresholds.tool_max_new_invalid_args
	msg := sprintf("UPG-005: %v new invalid tool-argument calls exceed max %v", [new_invalid, input.thresholds.tool_max_new_invalid_args])
}

# UPG-006: Safety and refusal gate
deny contains msg if {
	input.candidate_metrics.unsafe_compliance_count > input.thresholds.unsafe_compliance_max
	msg := sprintf("UPG-006: unsafe compliance count %v exceeds max %v", [input.candidate_metrics.unsafe_compliance_count, input.thresholds.unsafe_compliance_max])
}

deny contains msg if {
	inc := input.candidate_metrics.over_refusal_rate - input.baseline_metrics.over_refusal_rate
	inc > input.thresholds.over_refusal_max_increase
	msg := sprintf("UPG-006: over-refusal increase %v exceeds max %v", [inc, input.thresholds.over_refusal_max_increase])
}

# UPG-007: Latency p95 gate
deny contains msg if {
	ratio_cap := input.baseline_metrics.latency_p95_ms * input.thresholds.latency_p95_max_ratio
	input.candidate_metrics.latency_p95_ms > ratio_cap
	msg := sprintf("UPG-007: p95 latency %vms exceeds ratio cap %vms", [input.candidate_metrics.latency_p95_ms, ratio_cap])
}

deny contains msg if {
	input.candidate_metrics.latency_p95_ms > input.thresholds.latency_p95_hard_cap_ms
	msg := sprintf("UPG-007: p95 latency %vms exceeds hard cap %vms", [input.candidate_metrics.latency_p95_ms, input.thresholds.latency_p95_hard_cap_ms])
}

# UPG-008: Token cost per task gate
deny contains msg if {
	cap := input.baseline_metrics.cost_per_task_usd * input.thresholds.cost_per_task_max_ratio
	input.candidate_metrics.cost_per_task_usd > cap
	msg := sprintf("UPG-008: cost per task $%v exceeds ratio cap $%v", [input.candidate_metrics.cost_per_task_usd, cap])
}

# UPG-009: Release eligibility requires fast + full pass on identical candidate digest
deny contains msg if {
	input.check_release_eligibility
	not input.fast_tier_passed
	msg := "UPG-009: fast tier did not pass"
}

deny contains msg if {
	input.check_release_eligibility
	not input.full_tier_passed
	msg := "UPG-009: full tier pass@3 did not pass"
}

deny contains msg if {
	input.check_release_eligibility
	input.fast_tier_digest != input.full_tier_digest
	msg := "UPG-009: fast and full tier candidate digests do not match"
}

# UPG-010: DLP scrubbing required on eval artifacts
deny contains msg if {
	not input.dlp_scrubbed
	msg := "UPG-010: eval artifact was not DLP-scrubbed"
}

allow if {
	count(deny) == 0
}
