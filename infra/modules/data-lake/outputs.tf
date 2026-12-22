output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "raw_bucket_name" {
  description = "Raw-zone bucket name. Also stores quarantine/."
  value       = aws_s3_bucket.raw.bucket
}

output "curated_bucket_name" {
  description = "Curated Parquet bucket name."
  value       = aws_s3_bucket.curated.bucket
}

output "artifacts_bucket_name" {
  description = "Glue script and wheel artifacts bucket name. D-009"
  value       = aws_s3_bucket.artifacts.bucket
}

output "athena_results_bucket_name" {
  description = "Athena query-results bucket name."
  value       = aws_s3_bucket.athena_results.bucket
}

output "glue_database_name" {
  description = "Glue Catalog database name."
  value       = aws_glue_catalog_database.optical.name
}

output "glue_table_name" {
  description = "Curated optical-tests Glue table name."
  value       = aws_glue_catalog_table.optical_tests.name
}

output "glue_job_name" {
  description = "Glue Python Shell ETL job name."
  value       = aws_glue_job.optical_etl.name
}

output "glue_role_arn" {
  description = "Least-privilege Glue ETL role ARN."
  value       = aws_iam_role.glue_etl.arn
}

output "athena_workgroup" {
  description = "Athena workgroup name."
  value       = aws_athena_workgroup.optical.name
}

output "enable_scheduled_etl" {
  description = "Whether the scheduled Glue ETL trigger is created. D-007"
  value       = var.enable_scheduled_etl
}

output "aws_region" {
  description = "Region passed into the module."
  value       = var.aws_region
}

output "enable_live_compute" {
  description = "Echo of the environment live-compute flag."
  value       = local.live_compute_enabled
}
