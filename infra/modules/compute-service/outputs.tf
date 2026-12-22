output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Whether hourly compute is enabled for this environment. D-002, D-011"
  value       = local.create_live_compute
}

output "alb_dns_name" {
  description = "Public DNS name of the query API ALB, or null when live compute is off."
  value       = var.enable_live_compute ? aws_lb.query_api[0].dns_name : null
}

output "ecs_cluster_name" {
  description = "ECS cluster name, or null when live compute is off."
  value       = var.enable_live_compute ? aws_ecs_cluster.query_api[0].name : null
}

output "ecs_service_name" {
  description = "ECS service name, or null when live compute is off."
  value       = var.enable_live_compute ? aws_ecs_service.query_api[0].name : null
}

output "ecr_repository_url" {
  description = "ECR repository URL for the query API image, or null when live compute is off."
  value       = var.enable_live_compute ? aws_ecr_repository.query_api[0].repository_url : null
}
