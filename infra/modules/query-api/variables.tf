variable "environment" {
  type        = string
  description = "Deployment environment name (dev, test, or prod)."

  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "environment must be one of: dev, test, prod."
  }
}

variable "project" {
  type        = string
  description = "Project tag and naming token."
  default     = "photonics"
}

variable "aws_region" {
  type        = string
  description = "AWS region for query-api resources. D-003"
  default     = "ca-central-1"
}

variable "artifacts_bucket_name" {
  type        = string
  description = "Dedicated artifacts bucket that stores the Lambda zip. D-009"
}

variable "curated_bucket_name" {
  type        = string
  description = "Curated Parquet bucket the API lists and Athena scans."
}

variable "athena_results_bucket_name" {
  type        = string
  description = "Athena query-results bucket."
}

variable "glue_database_name" {
  type        = string
  description = "Glue Catalog database used by Athena."
}

variable "glue_table_name" {
  type        = string
  description = "Curated optical-tests Glue table name."
  default     = "optical_tests"
}

variable "athena_workgroup" {
  type        = string
  description = "Athena workgroup name."
}

variable "lambda_package_path" {
  type        = string
  description = "Local path to the Lambda deployment zip built by scripts/build_api_lambda.py."
  default     = ""
}

variable "throttling_rate_limit" {
  type        = number
  description = "HTTP API Gateway default steady-state request rate (requests per second). D-012"
  default     = 5
}

variable "throttling_burst_limit" {
  type        = number
  description = "HTTP API Gateway default burst request limit. D-012"
  default     = 10
}

variable "lambda_reserved_concurrency" {
  type        = number
  description = "Reserved concurrent executions cap for the query API Lambda. Default null leaves the function unreserved so low-quota accounts can apply. D-012"
  default     = null
  nullable    = true
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged with the mandatory Environment, Project, and ManagedBy tags."
  default     = {}
}
