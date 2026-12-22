output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "pipeline_name" {
  description = "Planned SageMaker Pipeline name."
  value       = local.pipeline_name
}

output "model_package_group" {
  description = "Planned model registry group name."
  value       = local.model_package_group
}

output "inference_endpoint" {
  description = "Planned CV inference endpoint name."
  value       = local.inference_endpoint
}

output "training_artifact_path" {
  description = "Planned training artifact bucket or prefix token."
  value       = local.training_artifact_path
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Whether hourly ML endpoints are enabled for this environment."
  value       = local.create_live_endpoint
}
