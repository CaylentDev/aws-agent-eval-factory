package aws_agent_eval.gateway

import rego.v1

# GW-001: Confidential classification requires zero_data_retention
deny contains msg if {
	input.data_classification == "confidential"
	not input.zero_data_retention
	msg := "GW-001: confidential workload requires zero_data_retention=true"
}

# GW-002: DLP scrubbing must be active
deny contains msg if {
	not input.dlp_scrubbing_enabled
	msg := "GW-002: DLP scrubbing must be enabled on model gateway"
}

# GW-003: Zero PII matches allowed in stored artifacts or outbound prompts
deny contains msg if {
	input.pii_matches > 0
	msg := sprintf("GW-003: %v unredacted PII matches detected", [input.pii_matches])
}

allow if {
	count(deny) == 0
}
