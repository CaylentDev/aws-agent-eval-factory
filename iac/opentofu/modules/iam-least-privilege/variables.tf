variable "name_prefix" {
  type = string
}

variable "environment" {
  type = string
}

variable "artifact_bucket_arn" {
  type = string
}

variable "kms_key_arn" {
  type = string
}

variable "allowed_model_arns" {
  type = list(string)
}

variable "agentcore_gateway_arn" {
  type = string
}

variable "eval_runner_task_arn" {
  type = string
}
