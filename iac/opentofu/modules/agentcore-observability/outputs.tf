output "trace_log_group_name" {
  value = aws_cloudwatch_log_group.agentcore_traces.name
}

output "latency_alarm_arn" {
  value = aws_cloudwatch_metric_alarm.latency_p95_rollback.arn
}

output "safety_alarm_arn" {
  value = aws_cloudwatch_metric_alarm.safety_regression_rollback.arn
}
