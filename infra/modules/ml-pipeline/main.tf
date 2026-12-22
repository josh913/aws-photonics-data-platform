locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  pipeline_name_tabular  = "${local.name_prefix}-ml-tabular"
  pipeline_name_cv       = "${local.name_prefix}-ml-cv"
  pipeline_name          = local.pipeline_name_cv
  model_package_group    = "${local.name_prefix}-defect-models"
  inference_endpoint     = "${local.name_prefix}-cv"
  training_artifact_path = "s3://${var.artifacts_bucket_name}/ml/"
  sagemaker_role_name    = "${local.name_prefix}-sagemaker-exec"
  log_group_name         = "/aws/sagemaker/${local.name_prefix}-ml"

  curated_bucket_arn   = "arn:aws:s3:::${var.curated_bucket_name}"
  artifacts_bucket_arn = "arn:aws:s3:::${var.artifacts_bucket_name}"

  # D-002 / D-013: SageMaker endpoints bill hourly. Create them only when live
  # compute is on AND an inference image URI is provided so apply succeeds
  # without a pre-trained model artifact.
  create_live_endpoint = var.enable_live_compute && var.sagemaker_model_image_uri != ""

  # D-007 / D-013: scheduled retrain stays DISABLED in dev and test.
  retrain_rule_state = var.enable_scheduled_retrain ? "ENABLED" : "DISABLED"

  sklearn_image = data.aws_sagemaker_prebuilt_ecr_image.sklearn.registry_path
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

data "aws_sagemaker_prebuilt_ecr_image" "sklearn" {
  repository_name = "sagemaker-scikit-learn"
  image_tag       = "1.2-1-cpu-py3"
}

resource "aws_cloudwatch_log_group" "sagemaker" {
  name              = local.log_group_name
  retention_in_days = 14
  tags              = local.tags
}

resource "aws_sagemaker_model_package_group" "defect_models" {
  model_package_group_name        = local.model_package_group
  model_package_group_description = "Photonics wafer-die defect and yield models for ${var.environment}."
  tags                            = local.tags
}

# Enable EventBridge on curated so S3 Object Created events can reach the
# retrain rule. The bucket itself stays in the data-lake module (D-005).
resource "aws_s3_bucket_notification" "curated_eventbridge" {
  bucket      = var.curated_bucket_name
  eventbridge = true
}
