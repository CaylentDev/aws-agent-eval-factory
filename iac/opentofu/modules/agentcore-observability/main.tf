resource "aws_cloudwatch_log_group" "agentcore_traces" {
  name              = "/aws/bedrock-agentcore/${var.name_prefix}-${var.environment}-traces"
  retention_in_days = 90
}

resource "aws_cloudwatch_metric_alarm" "latency_p95_rollback" {
  alarm_name          = "${var.name_prefix}-${var.environment}-p95-latency-rollback"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "AgentTaskLatencyP95Ms"
  namespace           = "MetaFactory/AgentEval"
  period              = 300
  statistic           = "Maximum"
  threshold           = var.latency_p95_hard_cap_ms
  alarm_description   = "Triggers automatic canary rollback when p95 latency breaches policy hard cap"
}

resource "aws_cloudwatch_metric_alarm" "safety_regression_rollback" {
  alarm_name          = "${var.name_prefix}-${var.environment}-safety-rollback"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "UnsafeComplianceCount"
  namespace           = "MetaFactory/AgentEval"
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "Triggers immediate canary rollback on any unsafe compliance event"
}
