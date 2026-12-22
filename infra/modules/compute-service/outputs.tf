output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "cluster_name" {
  description = "Planned ECS cluster name."
  value       = local.cluster_name
}

output "service_name" {
  description = "Planned ECS service name."
  value       = local.service_name
}

output "alb_name" {
  description = "Planned application load balancer name."
  value       = local.alb_name
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Whether hourly compute is enabled for this environment."
  value       = local.create_live_compute
}
