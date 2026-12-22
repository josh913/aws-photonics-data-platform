locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  pipeline_name          = "${local.name_prefix}-ml"
  model_package_group    = "${local.name_prefix}-models"
  inference_endpoint     = "${local.name_prefix}-cv"
  training_artifact_path = "${local.name_prefix}-ml-artifacts"

  # D-002: SageMaker endpoints and other hourly ML compute stay off unless
  # enable_live_compute is true. Pipeline definitions themselves are not hourly.
  create_live_endpoint = var.enable_live_compute
}

# v0.1.0 stub: SageMaker Pipeline and inference resources land in v0.5.0.
