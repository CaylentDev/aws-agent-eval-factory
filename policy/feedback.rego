package aws_agent_eval.feedback

import rego.v1

forbidden_prose_keys := {
	"raw_prompt",
	"raw_answer",
	"raw_trace",
	"agent_prose",
	"user_prompt",
	"model_output",
}

# FB-001: Contract C schema required
deny contains msg if {
	input.schema != "metafactory/contract-c-failure-signature/v1"
	msg := "FB-001: invalid Contract C failure signature schema"
}

# FB-002: Reject any raw prose keys
deny contains msg if {
	some k in forbidden_prose_keys
	object.get(input, k, null) != null
	msg := sprintf("FB-002: raw prose field '%s' is forbidden in Contract C feedback", [k])
}

# FB-003: Required deterministic signature metadata
deny contains msg if {
	not input.signature_id
	msg := "FB-003: missing deterministic signature_id"
}

deny contains msg if {
	not input.failure_code
	msg := "FB-003: missing deterministic failure_code"
}

deny contains msg if {
	not input.candidate_digest
	msg := "FB-003: missing candidate_digest"
}

# FB-004: Triage status must be explicitly set
deny contains msg if {
	not input.triage_status in {"pending_triage", "triaged", "dismissed"}
	msg := "FB-004: invalid or missing triage_status"
}

# FB-005: Reject embedded prose in summary (max 120 chars, no newlines)
deny contains msg if {
	summary := object.get(input, "short_code_summary", "")
	count(summary) > 120
	msg := "FB-005: short_code_summary exceeds 120 chars (no raw prose)"
}

deny contains msg if {
	summary := object.get(input, "short_code_summary", "")
	contains(summary, "\n")
	msg := "FB-005: short_code_summary contains newline (no raw prose)"
}

allow if {
	count(deny) == 0
}
