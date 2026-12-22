# D-013: EventBridge rules are $0/mo. Default DISABLED in dev/test.
# Targets and Lambda permissions live in the query-api module so this
# module does not depend on the Lambda function (avoids a cycle).

resource "aws_cloudwatch_event_rule" "scheduled_retrain" {
  name                = "${local.name_prefix}-ml-scheduled-retrain"
  description         = "Scheduled drift and retrain check for SageMaker Pipelines."
  schedule_expression = "rate(1 day)"
  state               = local.retrain_rule_state
  tags                = local.tags
}

resource "aws_cloudwatch_event_rule" "curated_arrival" {
  name        = "${local.name_prefix}-ml-curated-arrival"
  description = "Retrain trigger when curated optical-test objects arrive."
  state       = local.retrain_rule_state
  tags        = local.tags

  event_pattern = jsonencode({
    source        = ["aws.s3"]
    "detail-type" = ["Object Created"]
    detail = {
      bucket = {
        name = [var.curated_bucket_name]
      }
      object = {
        key = [{ prefix = "curated/optical_tests/" }]
      }
    }
  })
}
