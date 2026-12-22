locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  raw_bucket_name     = "${local.name_prefix}-raw"
  curated_bucket_name = "${local.name_prefix}-curated"
  glue_database_name  = replace("${local.name_prefix}-catalog", "-", "_")
  athena_workgroup    = "${local.name_prefix}-athena"

  # D-002: data-lake resources are serverless. The flag is accepted so every
  # environment root can pass a uniform module interface.
  live_compute_enabled = var.enable_live_compute
}

# v0.1.0 stub: S3, Glue, and Athena resources land in v0.2.0.
