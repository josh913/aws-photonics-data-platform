resource "aws_cloudwatch_log_group" "query_api" {
  name              = local.log_group
  retention_in_days = 14
  tags              = local.tags
}

# D-010: store the Lambda zip in photonics-{env}-artifacts (D-009), not raw.
resource "aws_s3_object" "api_lambda" {
  bucket       = var.artifacts_bucket_name
  key          = local.lambda_package_key
  source       = local.lambda_package_path
  etag         = filemd5(local.lambda_package_path)
  content_type = "application/zip"
  tags         = local.tags
}

resource "aws_lambda_function" "query_api" {
  function_name     = local.function_name
  role              = aws_iam_role.query_api.arn
  handler           = "photonics_platform.api.lambda_handler.handler"
  runtime           = "python3.12"
  memory_size       = 512
  timeout           = 30
  s3_bucket         = var.artifacts_bucket_name
  s3_key            = aws_s3_object.api_lambda.key
  s3_object_version = aws_s3_object.api_lambda.version_id
  source_code_hash  = filebase64sha256(local.lambda_package_path)
  tags              = local.tags

  # D-012: reserved concurrency caps Lambda fan-out and denial-of-wallet spend.
  reserved_concurrent_executions = var.lambda_reserved_concurrency

  environment {
    variables = {
      ENVIRONMENT            = var.environment
      ATHENA_DATABASE        = var.glue_database_name
      ATHENA_WORKGROUP       = var.athena_workgroup
      ATHENA_OUTPUT_LOCATION = local.athena_output_location
      CURATED_BUCKET         = var.curated_bucket_name
      API_KEY_SSM_PARAM      = aws_ssm_parameter.api_key.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.query_api,
    aws_iam_role_policy.query_api,
    aws_s3_object.api_lambda,
  ]
}
