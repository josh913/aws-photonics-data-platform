locals {
  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  # D-013: prod defaults to sagemaker CV mode when live compute is on.
  cv_inference_mode = var.enable_live_compute ? "sagemaker" : "local"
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

module "ml_pipeline" {
  source = "../../modules/ml-pipeline"

  environment               = var.environment
  project                   = var.project
  aws_region                = var.aws_region
  enable_live_compute       = var.enable_live_compute
  enable_scheduled_retrain  = var.enable_scheduled_retrain
  curated_bucket_name       = module.data_lake.curated_bucket_name
  artifacts_bucket_name     = module.data_lake.artifacts_bucket_name
  sagemaker_model_image_uri = var.sagemaker_model_image_uri
  tags                      = local.mandatory_tags
}

module "compute_service" {
  source = "../../modules/compute-service"

  environment                     = var.environment
  project                         = var.project
  aws_region                      = var.aws_region
  enable_live_compute             = var.enable_live_compute
  curated_bucket_name             = module.data_lake.curated_bucket_name
  athena_results_bucket_name      = module.data_lake.athena_results_bucket_name
  glue_database_name              = module.data_lake.glue_database_name
  glue_table_name                 = module.data_lake.glue_table_name
  athena_workgroup                = module.data_lake.athena_workgroup
  api_key_ssm_param_name          = module.query_api.api_key_ssm_parameter_name
  api_key_ssm_param_arn           = module.query_api.api_key_ssm_parameter_arn
  cv_inference_mode               = local.cv_inference_mode
  sagemaker_endpoint_name         = module.ml_pipeline.inference_endpoint
  sagemaker_pipeline_name_tabular = module.ml_pipeline.pipeline_name_tabular
  sagemaker_pipeline_name_cv      = module.ml_pipeline.pipeline_name_cv
  tags                            = local.mandatory_tags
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
  lambda_reserved_concurrency     = 5
  enable_live_compute             = var.enable_live_compute
  cv_inference_mode               = local.cv_inference_mode
  sagemaker_endpoint_name         = module.ml_pipeline.inference_endpoint
  sagemaker_pipeline_name_tabular = module.ml_pipeline.pipeline_name_tabular
  sagemaker_pipeline_name_cv      = module.ml_pipeline.pipeline_name_cv
  scheduled_retrain_rule_name     = module.ml_pipeline.scheduled_retrain_rule_name
  scheduled_retrain_rule_arn      = module.ml_pipeline.scheduled_retrain_rule_arn
  curated_arrival_rule_name       = module.ml_pipeline.curated_arrival_rule_name
  curated_arrival_rule_arn        = module.ml_pipeline.curated_arrival_rule_arn
  tags                            = local.mandatory_tags
}
