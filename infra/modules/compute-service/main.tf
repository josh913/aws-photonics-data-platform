locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  cluster_name = "${local.name_prefix}-api"
  service_name = "${local.name_prefix}-api"
  alb_name     = "${local.name_prefix}-alb"

  # D-002: ALB, ECS Fargate, and NAT Gateway stay off unless enable_live_compute is true.
  create_live_compute = var.enable_live_compute
}

# v0.1.0 stub: live compute resources land in v0.4.0 and remain gated by
# local.create_live_compute.
