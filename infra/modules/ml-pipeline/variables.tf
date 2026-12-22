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
  description = "AWS region for ML pipeline resources. D-003"
  default     = "ca-central-1"
}

variable "enable_live_compute" {
  type        = bool
  description = "When true, hourly ML compute such as SageMaker endpoints may be created. D-002"
  default     = false
}

variable "enable_scheduled_retrain" {
  type        = bool
  description = "When true, scheduled and S3-event retrain rules are ENABLED. Default false in dev/test. D-007, D-013"
  default     = false
}

variable "curated_bucket_name" {
  type        = string
  description = "Curated Parquet bucket read by SageMaker processing jobs."
}

variable "artifacts_bucket_name" {
  type        = string
  description = "Artifacts bucket for ML prefixes under ml/*. D-009"
}

variable "sagemaker_model_image_uri" {
  type        = string
  description = "Optional inference image URI. Endpoints are created only when this is set and enable_live_compute is true. D-013"
  default     = ""
}

variable "tags" {
  type        = map(string)
  description = "Additional tags merged with the mandatory Environment, Project, and ManagedBy tags."
  default     = {}
}
