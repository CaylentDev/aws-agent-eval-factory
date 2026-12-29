output "cluster_arn" {
  value = aws_ecs_cluster.eval_runner.arn
}

output "task_definition_arn" {
  value = aws_ecs_task_definition.eval_runner.arn
}
