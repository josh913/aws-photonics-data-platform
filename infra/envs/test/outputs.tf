output "environment" {
  description = "Environment name for this root."
  value       = var.environment
}

output "aws_region" {
  description = "AWS region for this root."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Live-compute flag for this environment. D-002"
  value       = var.enable_live_compute
}

output "name_prefix" {
  description = "Shared naming prefix for this environment."
  value       = module.data_lake.name_prefix
}

output "enable_scheduled_etl" {
  description = "Scheduled ETL flag for this environment. D-007"
  value       = var.enable_scheduled_etl
}

output "data_lake" {
  description = "Data-lake module outputs."
  value = {
    raw_bucket_name            = module.data_lake.raw_bucket_name
    curated_bucket_name        = module.data_lake.curated_bucket_name
    artifacts_bucket_name      = module.data_lake.artifacts_bucket_name
    athena_results_bucket_name = module.data_lake.athena_results_bucket_name
    glue_database_name         = module.data_lake.glue_database_name
    glue_table_name            = module.data_lake.glue_table_name
    glue_job_name              = module.data_lake.glue_job_name
    athena_workgroup           = module.data_lake.athena_workgroup
    enable_scheduled_etl       = module.data_lake.enable_scheduled_etl
    tags                       = module.data_lake.tags
  }
}

output "compute_service" {
  description = "Compute-service module outputs."
  value = {
    cluster_name        = module.compute_service.cluster_name
    service_name        = module.compute_service.service_name
    alb_name            = module.compute_service.alb_name
    enable_live_compute = module.compute_service.enable_live_compute
    tags                = module.compute_service.tags
  }
}

output "api_base_url" {
  description = "HTTP API Gateway base URL for the query service."
  value       = module.query_api.api_base_url
}

output "query_api" {
  description = "Query API module outputs."
  value = {
    api_base_url         = module.query_api.api_base_url
    lambda_function_name = module.query_api.lambda_function_name
    http_api_id          = module.query_api.http_api_id
    tags                 = module.query_api.tags
  }
}

output "ml_pipeline" {
  description = "ML pipeline module outputs."
  value = {
    pipeline_name          = module.ml_pipeline.pipeline_name
    model_package_group    = module.ml_pipeline.model_package_group
    inference_endpoint     = module.ml_pipeline.inference_endpoint
    training_artifact_path = module.ml_pipeline.training_artifact_path
    enable_live_compute    = module.ml_pipeline.enable_live_compute
    tags                   = module.ml_pipeline.tags
  }
}
