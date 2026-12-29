resource "aws_sqs_queue" "trigger_dlq" {
  name                      = "${var.name_prefix}-${var.environment}-trigger-dlq"
  message_retention_seconds = 1209600
}

resource "aws_cloudwatch_event_rule" "scheduled_drift" {
  name                = "${var.name_prefix}-${var.environment}-drift-schedule"
  description         = "Scheduled drift and regression check for production Bedrock agents"
  schedule_expression = var.schedule_expression
}

resource "aws_cloudwatch_event_rule" "model_release_change" {
  name        = "${var.name_prefix}-${var.environment}-model-release"
  description = "Trigger evaluation when a new Bedrock Claude model or agent config change is published"
  event_pattern = jsonencode({
    source = ["aws.bedrock", "metafactory.agentcore"]
    detail-type = [
      "Bedrock Model Release Available",
      "AgentCore Configuration Changed"
    ]
  })
}
