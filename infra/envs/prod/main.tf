locals {
  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }
}

module "data_lake" {
  source = "../../modules/data-lake"

  environment          = var.environment
  project              = var.project
  aws_region           = var.aws_region
  enable_live_compute  = var.enable_live_compute
  enable_scheduled_etl = var.enable_scheduled_etl
  tags                 = local.mandatory_tags
}

module "compute_service" {
  source = "../../modules/compute-service"

  environment                = var.environment
  project                    = var.project
  aws_region                 = var.aws_region
  enable_live_compute        = var.enable_live_compute
  curated_bucket_name        = module.data_lake.curated_bucket_name
  athena_results_bucket_name = module.data_lake.athena_results_bucket_name
  glue_database_name         = module.data_lake.glue_database_name
  glue_table_name            = module.data_lake.glue_table_name
  athena_workgroup           = module.data_lake.athena_workgroup
  api_key_ssm_param_name     = module.query_api.api_key_ssm_parameter_name
  api_key_ssm_param_arn      = module.query_api.api_key_ssm_parameter_arn
  tags                       = local.mandatory_tags
}

module "query_api" {
  source = "../../modules/query-api"

  environment                = var.environment
  project                    = var.project
  aws_region                 = var.aws_region
  artifacts_bucket_name      = module.data_lake.artifacts_bucket_name
  curated_bucket_name        = module.data_lake.curated_bucket_name
  athena_results_bucket_name = module.data_lake.athena_results_bucket_name
  glue_database_name         = module.data_lake.glue_database_name
  glue_table_name            = module.data_lake.glue_table_name
  athena_workgroup           = module.data_lake.athena_workgroup
  # D-012: prod accounts keep a per-function reserved concurrency cap.
  lambda_reserved_concurrency = 5
  tags                        = local.mandatory_tags
}

module "ml_pipeline" {
  source = "../../modules/ml-pipeline"

  environment         = var.environment
  project             = var.project
  aws_region          = var.aws_region
  enable_live_compute = var.enable_live_compute
  tags                = local.mandatory_tags
}
