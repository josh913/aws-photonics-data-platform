locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  raw_bucket_name            = "${local.name_prefix}-raw"
  curated_bucket_name        = "${local.name_prefix}-curated"
  artifacts_bucket_name      = "${local.name_prefix}-artifacts"
  athena_results_bucket_name = "${local.name_prefix}-athena-results"
  glue_database_name         = replace("${local.name_prefix}-catalog", "-", "_")
  glue_table_name            = "optical_tests"
  glue_job_name              = "${local.name_prefix}-optical-etl"
  glue_role_name             = "${local.name_prefix}-glue-etl"
  athena_workgroup           = "${local.name_prefix}-athena"

  # D-002: data-lake resources are serverless. The flag is accepted so every
  # environment root can pass a uniform module interface.
  live_compute_enabled = var.enable_live_compute

  glue_script_key  = "scripts/glue_job.py"
  glue_package_key = "scripts/photonics_platform-0.4.2-py3-none-any.whl"
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
