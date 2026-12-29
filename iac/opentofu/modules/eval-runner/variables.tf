variable "name_prefix" {
  type = string
}

variable "environment" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "eval_runner_role_arn" {
  type = string
}

variable "artifact_bucket_name" {
  type = string
}

variable "baseline_model_id" {
  type = string
}

variable "candidate_model_ids" {
  type = list(string)
}
