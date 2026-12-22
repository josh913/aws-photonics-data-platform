# D-002 / D-013: hourly SageMaker inference resources stay off unless live
# compute is enabled AND an inference image URI is provided. Idle dev/test
# therefore create zero hourly ML resources, and apply does not need a
# pre-trained model artifact in S3.

resource "aws_sagemaker_model" "cv" {
  count              = local.create_live_endpoint ? 1 : 0
  name               = "${local.name_prefix}-cv-model"
  execution_role_arn = aws_iam_role.sagemaker_exec.arn
  tags               = local.tags

  primary_container {
    image = var.sagemaker_model_image_uri
  }
}

resource "aws_sagemaker_endpoint_configuration" "cv" {
  count = local.create_live_endpoint ? 1 : 0
  name  = "${local.name_prefix}-cv-config"
  tags  = local.tags

  production_variants {
    variant_name           = "AllTraffic"
    model_name             = aws_sagemaker_model.cv[0].name
    initial_instance_count = 1
    instance_type          = "ml.m5.large"
  }
}

resource "aws_sagemaker_endpoint" "cv" {
  count                = local.create_live_endpoint ? 1 : 0
  name                 = local.inference_endpoint
  endpoint_config_name = aws_sagemaker_endpoint_configuration.cv[0].name
  tags                 = local.tags
}
