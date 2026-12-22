variable "environment" {
  type        = string
  description = "Deployment environment name."
  default     = "test"

  validation {
    condition     = var.environment == "test"
    error_message = "The test root must use environment = \"test\"."
  }
}

variable "project" {
  type        = string
  description = "Project tag and naming token."
  default     = "photonics"
}

variable "aws_region" {
  type        = string
  description = "AWS region for this environment. D-003"
  default     = "ca-central-1"
}

variable "enable_live_compute" {
  type        = bool
  description = "Cost guardrail for hourly AWS resources. D-002"
  default     = false
}

variable "enable_scheduled_etl" {
  type        = bool
  description = "Scheduled Glue ETL trigger. Keep false in test for $0 idle cost. D-007"
  default     = false
}

variable "enable_scheduled_retrain" {
  type        = bool
  description = "Scheduled and S3-event retrain rules. Keep false in test for $0 idle cost. D-007, D-013"
  default     = false
}

variable "sagemaker_model_image_uri" {
  type        = string
  description = "Optional SageMaker inference image URI. Leave empty so apply needs no model artifact. D-013"
  default     = ""
}

variable "assume_role_arn" {
  type        = string
  description = "Optional IAM role ARN for the AWS Organizations multi-account upgrade path (D-001). Leave unset for single-account use. Do not commit account IDs."
  default     = null
}
