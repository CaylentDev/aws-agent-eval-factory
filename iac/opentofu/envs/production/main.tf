module "eval_artifacts_s3" {
  source      = "../../modules/eval-artifacts-s3"
  name_prefix = var.name_prefix
  environment = var.environment
}

module "iam_least_privilege" {
  source                = "../../modules/iam-least-privilege"
  name_prefix           = var.name_prefix
  environment           = var.environment
  artifact_bucket_arn   = module.eval_artifacts_s3.bucket_arn
  kms_key_arn           = module.eval_artifacts_s3.kms_key_arn
  allowed_model_arns    = var.allowed_model_arns
  agentcore_gateway_arn = var.agentcore_gateway_arn
  eval_runner_task_arn  = "arn:aws:ecs:${var.aws_region}:000000000000:task-definition/${var.name_prefix}-${var.environment}-eval-runner:*"
}

module "eval_runner" {
  source               = "../../modules/eval-runner"
  name_prefix          = var.name_prefix
  environment          = var.environment
  aws_region           = var.aws_region
  eval_runner_role_arn = module.iam_least_privilege.eval_runner_role_arn
  artifact_bucket_name = module.eval_artifacts_s3.bucket_name
  baseline_model_id    = var.baseline_model_id
  candidate_model_ids  = var.candidate_model_ids
}

module "triggers_eventbridge" {
  source      = "../../modules/triggers-eventbridge"
  name_prefix = var.name_prefix
  environment = var.environment
}

module "agentcore_observability" {
  source      = "../../modules/agentcore-observability"
  name_prefix = var.name_prefix
  environment = var.environment
}

module "budget" {
  source            = "../../modules/budget"
  name_prefix       = var.name_prefix
  environment       = var.environment
  monthly_limit_usd = var.monthly_limit_usd
}
