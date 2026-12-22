output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "pipeline_name" {
  description = "CV SageMaker Pipeline name."
  value       = aws_sagemaker_pipeline.cv.pipeline_name
}

output "pipeline_name_tabular" {
  description = "Tabular SageMaker Pipeline name."
  value       = aws_sagemaker_pipeline.tabular.pipeline_name
}

output "pipeline_name_cv" {
  description = "CV SageMaker Pipeline name."
  value       = aws_sagemaker_pipeline.cv.pipeline_name
}

output "model_package_group" {
  description = "Model registry group name."
  value       = aws_sagemaker_model_package_group.defect_models.model_package_group_name
}

output "inference_endpoint" {
  description = "CV inference endpoint name. Empty when the hourly endpoint is not created."
  value       = local.create_live_endpoint ? aws_sagemaker_endpoint.cv[0].name : ""
}

output "inference_endpoint_planned" {
  description = "Planned CV inference endpoint name, even when the hourly resource is gated off."
  value       = local.inference_endpoint
}

output "training_artifact_path" {
  description = "S3 prefix for ML training artifacts."
  value       = local.training_artifact_path
}

output "sagemaker_role_arn" {
  description = "SageMaker Pipelines execution role ARN."
  value       = aws_iam_role.sagemaker_exec.arn
}

output "cv_inference_mode" {
  description = "CV inference mode passed to the query API. local when live compute is off. D-013"
  value       = var.enable_live_compute ? "sagemaker" : "local"
}

output "enable_scheduled_retrain" {
  description = "Whether scheduled and S3-event retrain rules are enabled."
  value       = var.enable_scheduled_retrain
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Whether hourly ML endpoints may be created for this environment."
  value       = var.enable_live_compute
}

output "scheduled_retrain_rule_name" {
  description = "EventBridge rule name for scheduled retrain checks."
  value       = aws_cloudwatch_event_rule.scheduled_retrain.name
}

output "scheduled_retrain_rule_arn" {
  description = "EventBridge rule ARN for scheduled retrain checks."
  value       = aws_cloudwatch_event_rule.scheduled_retrain.arn
}

output "curated_arrival_rule_name" {
  description = "EventBridge rule name for curated S3 arrival events."
  value       = aws_cloudwatch_event_rule.curated_arrival.name
}

output "curated_arrival_rule_arn" {
  description = "EventBridge rule ARN for curated S3 arrival events."
  value       = aws_cloudwatch_event_rule.curated_arrival.arn
}
