data "aws_iam_policy_document" "ecs_tasks_assume" {
  count = var.enable_live_compute ? 1 : 0

  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  count              = var.enable_live_compute ? 1 : 0
  name               = local.execution_role
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume[0].json
  tags               = local.tags
}

data "aws_iam_policy_document" "execution" {
  count = var.enable_live_compute ? 1 : 0

  statement {
    sid       = "EcrAuth"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid    = "EcrPull"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:GetDownloadUrlForLayer",
      "ecr:BatchGetImage",
    ]
    resources = [aws_ecr_repository.query_api[0].arn]
  }

  statement {
    sid    = "WriteTaskLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "${aws_cloudwatch_log_group.query_api[0].arn}:*",
    ]
  }
}

resource "aws_iam_role_policy" "execution" {
  count  = var.enable_live_compute ? 1 : 0
  name   = "${local.execution_role}-policy"
  role   = aws_iam_role.execution[0].id
  policy = data.aws_iam_policy_document.execution[0].json
}

resource "aws_iam_role" "task" {
  count              = var.enable_live_compute ? 1 : 0
  name               = local.task_role
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_assume[0].json
  tags               = local.tags
}

# Least-privilege Athena/Glue/S3 permissions matching the v0.3.0 query-api role.
data "aws_iam_policy_document" "task" {
  count = var.enable_live_compute ? 1 : 0

  statement {
    sid    = "AthenaWorkgroupQueries"
    effect = "Allow"
    actions = [
      "athena:StartQueryExecution",
      "athena:GetQueryExecution",
      "athena:GetQueryResults",
    ]
    resources = [
      "arn:aws:athena:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:workgroup/${var.athena_workgroup}",
    ]
  }

  statement {
    sid    = "GlueCatalogRead"
    effect = "Allow"
    actions = [
      "glue:GetDatabase",
      "glue:GetTable",
      "glue:GetPartitions",
    ]
    resources = [
      "arn:aws:glue:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:catalog",
      "arn:aws:glue:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:database/${var.glue_database_name}",
      "arn:aws:glue:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:table/${var.glue_database_name}/${var.glue_table_name}",
    ]
  }

  statement {
    sid    = "ListCuratedLots"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:ListBucket",
    ]
    resources = [
      local.curated_arn,
      "${local.curated_arn}/curated/*",
    ]
  }

  statement {
    sid    = "AthenaResultsReadWrite"
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:ListBucket",
      "s3:GetBucketLocation",
    ]
    resources = [
      local.athena_results,
      "${local.athena_results}/*",
    ]
  }

  # D-013: ECS tasks share the dual-mode CV and retrain permissions.
  statement {
    sid    = "SageMakerCvInference"
    effect = "Allow"
    actions = [
      "sagemaker:InvokeEndpoint",
    ]
    resources = [
      "arn:aws:sagemaker:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:endpoint/${local.name_prefix}-cv",
    ]
  }

  statement {
    sid    = "SageMakerStartPipeline"
    effect = "Allow"
    actions = [
      "sagemaker:StartPipelineExecution",
      "sagemaker:DescribePipeline",
    ]
    resources = [
      "arn:aws:sagemaker:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:pipeline/${local.name_prefix}-ml-tabular",
      "arn:aws:sagemaker:${data.aws_region.current[0].name}:${data.aws_caller_identity.current[0].account_id}:pipeline/${local.name_prefix}-ml-cv",
    ]
  }

  # D-012: least-privilege read of the query API key SecureString.
  statement {
    sid       = "ReadQueryApiKey"
    effect    = "Allow"
    actions   = ["ssm:GetParameter"]
    resources = [var.api_key_ssm_param_arn]
  }

  statement {
    sid       = "DecryptQueryApiKey"
    effect    = "Allow"
    actions   = ["kms:Decrypt"]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["ssm.${data.aws_region.current[0].name}.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "task" {
  count  = var.enable_live_compute ? 1 : 0
  name   = "${local.task_role}-policy"
  role   = aws_iam_role.task[0].id
  policy = data.aws_iam_policy_document.task[0].json
}
