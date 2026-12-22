locals {
  mandatory_tags = {
    Environment = var.environment
    Project     = var.project
    ManagedBy   = "terraform"
  }
}

module "data_lake" {
  source = "../../modules/data-lake"

  environment          = var.environment
  project              = var.project
  aws_region           = var.aws_region
  enable_live_compute  = var.enable_live_compute
  enable_scheduled_etl = var.enable_scheduled_etl
  tags                 = local.mandatory_tags
}

module "compute_service" {
  source = "../../modules/compute-service"

  environment         = var.environment
  project             = var.project
  aws_region          = var.aws_region
  enable_live_compute = var.enable_live_compute
  tags                = local.mandatory_tags
}

module "ml_pipeline" {
  source = "../../modules/ml-pipeline"

  environment         = var.environment
  project             = var.project
  aws_region          = var.aws_region
  enable_live_compute = var.enable_live_compute
  tags                = local.mandatory_tags
}
