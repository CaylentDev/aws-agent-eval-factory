output "artifact_bucket_name" {
  value = module.eval_artifacts_s3.bucket_name
}

output "eval_runner_role_arn" {
  value = module.iam_least_privilege.eval_runner_role_arn
}

output "rollout_controller_role_arn" {
  value = module.iam_least_privilege.rollout_controller_role_arn
}

output "budget_name" {
  value = module.budget.budget_name
}
