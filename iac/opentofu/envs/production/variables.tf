variable "name_prefix" {
  type    = string
  default = "aws-agent-eval-upgrade"
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

variable "baseline_model_id" {
  type    = string
  default = "us.anthropic.claude-sonnet-4-6"
}

variable "candidate_model_ids" {
  type = list(string)
  default = [
    "global.anthropic.claude-sonnet-5-6",
    "global.anthropic.claude-opus-5-6",
  ]
}

variable "allowed_model_arns" {
  type = list(string)
  default = [
    "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-sonnet-4-6",
    "arn:aws:bedrock:us-east-1:000000000000:inference-profile/us.anthropic.claude-sonnet-4-6",
    "arn:aws:bedrock:us-east-1:000000000000:inference-profile/global.anthropic.claude-sonnet-5-6",
    "arn:aws:bedrock:us-east-1:000000000000:inference-profile/global.anthropic.claude-opus-5-6",
  ]
}

variable "agentcore_gateway_arn" {
  type    = string
  default = "arn:aws:bedrock-agentcore:us-east-1:000000000000:gateway/enterprise-policy-advisor-gw"
}

variable "monthly_limit_usd" {
  type    = string
  default = "300"
}
