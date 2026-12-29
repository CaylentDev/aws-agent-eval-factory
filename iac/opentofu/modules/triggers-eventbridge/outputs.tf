output "dlq_arn" {
  value = aws_sqs_queue.trigger_dlq.arn
}

output "drift_rule_arn" {
  value = aws_cloudwatch_event_rule.scheduled_drift.arn
}

output "model_release_rule_arn" {
  value = aws_cloudwatch_event_rule.model_release_change.arn
}
