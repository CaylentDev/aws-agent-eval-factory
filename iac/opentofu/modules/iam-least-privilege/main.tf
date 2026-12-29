data "aws_iam_policy_document" "ecs_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "events_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "eval_runner" {
  name               = "${var.name_prefix}-${var.environment}-eval-runner"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "eval_runner" {
  statement {
    sid    = "BedrockPinnedModelsOnly"
    effect = "Allow"
    actions = [
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream",
    ]
    resources = var.allowed_model_arns
  }

  statement {
    sid       = "ReadGoldenSuitePrefix"
    effect    = "Allow"
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [var.artifact_bucket_arn, "${var.artifact_bucket_arn}/golden-suites/*"]
  }

  statement {
    sid       = "WriteEvalArtifactsPrefix"
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = ["${var.artifact_bucket_arn}/eval-artifacts/*"]
  }

  statement {
    sid       = "FactoryKmsKeyOnly"
    effect    = "Allow"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [var.kms_key_arn]
  }
}

resource "aws_iam_role_policy" "eval_runner" {
  name   = "${var.name_prefix}-${var.environment}-eval-runner-policy"
  role   = aws_iam_role.eval_runner.id
  policy = data.aws_iam_policy_document.eval_runner.json
}

resource "aws_iam_role" "rollout_controller" {
  name               = "${var.name_prefix}-${var.environment}-rollout-controller"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "rollout_controller" {
  statement {
    sid       = "AgentCoreRoutingWeightsOnly"
    effect    = "Allow"
    actions   = ["bedrock-agentcore:UpdateGatewayTarget", "bedrock-agentcore:GetGatewayTarget"]
    resources = [var.agentcore_gateway_arn]
  }

  statement {
    sid       = "WriteRolloutRecordsOnly"
    effect    = "Allow"
    actions   = ["s3:PutObject", "s3:GetObject"]
    resources = ["${var.artifact_bucket_arn}/rollout-records/*"]
  }

  statement {
    sid       = "FactoryKmsKeyOnly"
    effect    = "Allow"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey"]
    resources = [var.kms_key_arn]
  }
}

resource "aws_iam_role_policy" "rollout_controller" {
  name   = "${var.name_prefix}-${var.environment}-rollout-policy"
  role   = aws_iam_role.rollout_controller.id
  policy = data.aws_iam_policy_document.rollout_controller.json
}

resource "aws_iam_role" "trigger_invoker" {
  name               = "${var.name_prefix}-${var.environment}-trigger-invoker"
  assume_role_policy = data.aws_iam_policy_document.events_assume.json
}

data "aws_iam_policy_document" "trigger_invoker" {
  statement {
    sid       = "StartEvalRunnerOnly"
    effect    = "Allow"
    actions   = ["ecs:RunTask"]
    resources = [var.eval_runner_task_arn]
  }
}

resource "aws_iam_role_policy" "trigger_invoker" {
  name   = "${var.name_prefix}-${var.environment}-trigger-policy"
  role   = aws_iam_role.trigger_invoker.id
  policy = data.aws_iam_policy_document.trigger_invoker.json
}
