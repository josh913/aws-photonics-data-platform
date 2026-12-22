output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "raw_bucket_name" {
  description = "Planned raw-zone bucket name."
  value       = local.raw_bucket_name
}

output "curated_bucket_name" {
  description = "Planned curated-zone bucket name."
  value       = local.curated_bucket_name
}

output "glue_database_name" {
  description = "Planned Glue Catalog database name."
  value       = local.glue_database_name
}

output "athena_workgroup" {
  description = "Planned Athena workgroup name."
  value       = local.athena_workgroup
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Echo of the environment live-compute flag."
  value       = local.live_compute_enabled
}
