resource "aws_cloudwatch_log_group" "eval_runner" {
  name              = "/aws/ecs/${var.name_prefix}-${var.environment}-eval-runner"
  retention_in_days = 90
}

resource "aws_ecs_cluster" "eval_runner" {
  name = "${var.name_prefix}-${var.environment}-cluster"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "eval_runner" {
  family                   = "${var.name_prefix}-${var.environment}-eval-runner"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "1024"
  memory                   = "2048"
  task_role_arn            = var.eval_runner_role_arn
  execution_role_arn       = var.eval_runner_role_arn

  container_definitions = jsonencode([
    {
      name      = "eval-runner"
      image     = "public.ecr.aws/docker/library/python:3.12-slim"
      essential = true
      environment = [
        { name = "AWS_REGION", value = var.aws_region },
        { name = "ARTIFACT_BUCKET", value = var.artifact_bucket_name },
        { name = "BASELINE_MODEL_ID", value = var.baseline_model_id },
        { name = "CANDIDATE_MODEL_IDS", value = join(",", var.candidate_model_ids) },
        { name = "ZERO_DATA_RETENTION", value = "true" },
        { name = "DLP_SCRUBBING_ENABLED", value = "true" }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.eval_runner.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "eval-runner"
        }
      }
    }
  ])
}
