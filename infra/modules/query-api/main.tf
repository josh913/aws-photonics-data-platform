locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  function_name = "${local.name_prefix}-query-api"
  role_name     = "${local.name_prefix}-query-api"
  api_name      = "${local.name_prefix}-http-api"
  log_group     = "/aws/lambda/${local.function_name}"

  lambda_package_path = (
    var.lambda_package_path != ""
    ? var.lambda_package_path
    : "${path.module}/.build/photonics_api_lambda.zip"
  )

  # D-010: Lambda zip lives in the dedicated artifacts bucket, not raw.
  lambda_package_key = "lambda/photonics_api_lambda.zip"

  athena_output_location = "s3://${var.athena_results_bucket_name}/queries/"

  curated_bucket_arn        = "arn:aws:s3:::${var.curated_bucket_name}"
  athena_results_bucket_arn = "arn:aws:s3:::${var.athena_results_bucket_name}"

  # D-012: SSM SecureString holds the shared X-API-Key for Lambda and ECS.
  api_key_ssm_name = "/photonics/${var.environment}/query-api/api-key"
}

# D-012: 32-character URL-safe key. Standard-tier SSM SecureString is $0/month.
resource "random_password" "api_key" {
  length  = 32
  special = false
}

resource "aws_ssm_parameter" "api_key" {
  name  = local.api_key_ssm_name
  type  = "SecureString"
  tier  = "Standard"
  value = random_password.api_key.result
  tags  = local.tags
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
