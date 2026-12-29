package aws_agent_eval.rollout

import rego.v1

ring_order := {
	"ring-0": 0,
	"ring-1": 1,
	"ring-2": 2,
	"ring-3": 3,
}

prev_ring_of := {
	"ring-1": "ring-0",
	"ring-2": "ring-1",
	"ring-3": "ring-2",
}

expected_traffic := {
	"ring-0": 0,
	"ring-1": 5,
	"ring-2": 25,
	"ring-3": 100,
}

# ROLL-001: Candidate must be release-eligible
deny contains msg if {
	not input.release_eligible
	msg := "ROLL-001: candidate is not release-eligible (fast + full pass@3 required)"
}

# ROLL-002: Valid target ring and traffic share
deny contains msg if {
	not ring_order[input.target_ring] >= 0
	msg := sprintf("ROLL-002: unknown target ring '%s'", [input.target_ring])
}

deny contains msg if {
	expected := expected_traffic[input.target_ring]
	input.traffic_pct != expected
	msg := sprintf("ROLL-002: ring '%s' requires %v%% traffic, got %v%%", [input.target_ring, expected, input.traffic_pct])
}

# ROLL-003..005: No skipping rings; previous ring must be upgraded, green, and soaked
deny contains msg if {
	prev := prev_ring_of[input.target_ring]
	not input.ring_status[prev].upgraded
	msg := sprintf("ROLL-003: cannot promote to '%s' before '%s' is upgraded (no ring skipping)", [input.target_ring, prev])
}

deny contains msg if {
	prev := prev_ring_of[input.target_ring]
	input.ring_status[prev].upgraded
	not input.ring_status[prev].green
	msg := sprintf("ROLL-004: cannot promote to '%s' while '%s' is not green", [input.target_ring, prev])
}

deny contains msg if {
	prev := prev_ring_of[input.target_ring]
	input.ring_status[prev].upgraded
	input.ring_status[prev].green
	input.ring_status[prev].consecutive_green_runs < input.required_soak_runs
	msg := sprintf("ROLL-005: '%s' soak unsatisfied (%v/%v green windows)", [prev, input.ring_status[prev].consecutive_green_runs, input.required_soak_runs])
}

# ROLL-006: Ring 3 requires named human sign-off bound to candidate digest
deny contains msg if {
	input.target_ring == "ring-3"
	not input.human_signoff.approved
	msg := "ROLL-006: Ring 3 production cutover requires named human sign-off"
}

deny contains msg if {
	input.target_ring == "ring-3"
	input.human_signoff.approved
	not input.human_signoff.approver
	msg := "ROLL-006: Ring 3 sign-off missing named approver"
}

deny contains msg if {
	input.target_ring == "ring-3"
	input.human_signoff.approved
	input.human_signoff.candidate_digest != input.candidate_digest
	msg := "ROLL-006: Ring 3 sign-off digest does not match candidate digest"
}

# ROLL-007: Active configuration drift blocks promotion
deny contains msg if {
	input.drift_detected
	msg := "ROLL-007: active configuration drift detected; promotion blocked"
}

# ROLL-008: Separation of duties (code_owners != release_manager)
deny contains msg if {
	input.code_owners == input.release_manager
	msg := "ROLL-008: separation of duties violated (code_owners == release_manager)"
}

allow if {
	count(deny) == 0
}
