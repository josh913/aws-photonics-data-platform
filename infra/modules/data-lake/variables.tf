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
  description = "AWS region for data-lake resources. D-003"
  default     = "ca-central-1"
}

variable "enable_live_compute" {
  type        = bool
  description = "Uniform environment flag. Data-lake resources stay serverless; hourly compute is gated in other modules. D-002"
  default     = false
}

variable "enable_scheduled_etl" {
  type        = bool
  description = "Create the scheduled Glue ETL trigger. Default false keeps dev/test at $0 idle; prod turns this on. D-007"
  default     = false
}

variable "etl_schedule_cron" {
  type        = string
  description = "Glue SCHEDULED trigger cron expression (UTC). Used only when enable_scheduled_etl is true."
  default     = "cron(0 6 * * ? *)"
}

variable "athena_bytes_scanned_cutoff" {
  type        = number
  description = "Hard Athena workgroup bytes-scanned cutoff per query."
  default     = 104857600 # 100 MiB
}

variable "raw_expiration_days" {
  type        = number
  description = "Days before raw and quarantine objects expire."
  default     = 90
}

variable "curated_expiration_days" {
  type        = number
  description = "Days before curated Parquet objects expire."
  default     = 365
}

variable "athena_results_expiration_days" {
  type        = number
  description = "Days before Athena query-result objects expire."
  default     = 14
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged with the mandatory Environment, Project, and ManagedBy tags."
  default     = {}
}
