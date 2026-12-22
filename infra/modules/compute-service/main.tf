locals {
  # D-001: isolate environments in a shared account with photonics-{env}-* names.
  name_prefix = "photonics-${var.environment}"

  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }

  tags = merge(var.tags, local.mandatory_tags)

  cluster_name    = "${local.name_prefix}-cluster"
  service_name    = "${local.name_prefix}-query-api"
  alb_name        = "${local.name_prefix}-alb"
  target_group    = "${local.name_prefix}-query-api"
  ecr_repository  = "${local.name_prefix}-query-api"
  log_group_name  = "/ecs/${local.name_prefix}-query-api"
  container_name  = "query-api"
  container_port  = 8000
  task_cpu        = 256
  task_memory     = 512
  desired_count   = 2
  min_capacity    = 1
  max_capacity    = 6
  vpc_cidr        = "10.42.0.0/16"
  public_cidrs    = ["10.42.1.0/24", "10.42.2.0/24"]
  execution_role  = "${local.name_prefix}-ecs-execution"
  task_role       = "${local.name_prefix}-ecs-task"
  athena_output   = "s3://${var.athena_results_bucket_name}/queries/"
  curated_arn     = "arn:aws:s3:::${var.curated_bucket_name}"
  athena_results  = "arn:aws:s3:::${var.athena_results_bucket_name}"
  ecr_url         = try(aws_ecr_repository.query_api[0].repository_url, null)
  container_image = coalesce(var.container_image, local.ecr_url != null ? "${local.ecr_url}:latest" : "unused")

  # D-002 / D-011: ALB, ECS Fargate, and related hourly resources stay off
  # unless enable_live_compute is true. Public-subnet demo networking avoids
  # NAT Gateway cost; private-subnet hardening is recorded in D-011.
  create_live_compute = var.enable_live_compute
}

data "aws_caller_identity" "current" {
  count = var.enable_live_compute ? 1 : 0
}

data "aws_region" "current" {
  count = var.enable_live_compute ? 1 : 0
}

data "aws_availability_zones" "available" {
  count = var.enable_live_compute ? 1 : 0
  state = "available"
}
