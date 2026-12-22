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

variable "tags" {
  type        = map(string)
  description = "Additional tags merged with the mandatory Environment, Project, and ManagedBy tags."
  default     = {}
}
