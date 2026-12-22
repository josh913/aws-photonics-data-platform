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
  description = "AWS region for compute-service resources. D-003"
  default     = "ca-central-1"
}

variable "enable_live_compute" {
  type        = bool
  description = "When true, hourly compute (ALB, ECS Fargate) may be created. D-002, D-011"
  default     = false
}

variable "container_image" {
  type        = string
  description = "Container image URI for the query API. Defaults to the environment ECR repository :latest tag."
  default     = null
}

variable "curated_bucket_name" {
  type        = string
  description = "Curated Parquet bucket the query API lists and Athena scans."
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

variable "api_key_ssm_param_name" {
  type        = string
  description = "SSM parameter name that stores the query API X-API-Key. D-012"
}

variable "api_key_ssm_param_arn" {
  type        = string
  description = "SSM parameter ARN granted to the ECS task role for GetParameter. D-012"
}

variable "cv_inference_mode" {
  type        = string
  description = "CV inference mode: local or sagemaker. D-013"
  default     = "local"
}

variable "sagemaker_endpoint_name" {
  type        = string
  description = "SageMaker CV endpoint name. Empty when the hourly endpoint is not created. D-013"
  default     = ""
}

variable "sagemaker_pipeline_name_tabular" {
  type        = string
  description = "Tabular SageMaker Pipeline name for retrain triggers. D-013"
  default     = ""
}

variable "sagemaker_pipeline_name_cv" {
  type        = string
  description = "CV SageMaker Pipeline name for retrain triggers. D-013"
  default     = ""
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged with the mandatory Environment, Project, and ManagedBy tags."
  default     = {}
}
