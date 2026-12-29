output "eval_runner_role_arn" {
  value = aws_iam_role.eval_runner.arn
}

output "rollout_controller_role_arn" {
  value = aws_iam_role.rollout_controller.arn
}

output "trigger_invoker_role_arn" {
  value = aws_iam_role.trigger_invoker.arn
}
