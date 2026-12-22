resource "aws_apigatewayv2_api" "query" {
  name          = local.api_name
  protocol_type = "HTTP"
  tags          = local.tags
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.query.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.query_api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "default" {
  api_id    = aws_apigatewayv2_api.query.id
  route_key = "$default"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.query.id
  name        = "$default"
  auto_deploy = true
  tags        = local.tags

  # D-012: stage throttling caps public request rate at $0 extra AWS cost.
  default_route_settings {
    throttling_rate_limit  = var.throttling_rate_limit
    throttling_burst_limit = var.throttling_burst_limit
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowHttpApiInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.query_api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.query.execution_arn}/*/*"
}

# D-013: EventBridge retrain rules invoke the same Lambda. Rules stay
# DISABLED in dev/test so idle environments do not start pipeline executions.
resource "aws_cloudwatch_event_target" "scheduled_retrain" {
  count     = var.scheduled_retrain_rule_name != "" ? 1 : 0
  rule      = var.scheduled_retrain_rule_name
  target_id = "query-api-retrain"
  arn       = aws_lambda_function.query_api.arn
}

resource "aws_cloudwatch_event_target" "curated_arrival" {
  count     = var.curated_arrival_rule_name != "" ? 1 : 0
  rule      = var.curated_arrival_rule_name
  target_id = "query-api-retrain"
  arn       = aws_lambda_function.query_api.arn
}

# D-013: count on the plan-time-known rule name. The rule ARN is unknown
# until apply, so it cannot decide how many permission instances to create.
resource "aws_lambda_permission" "scheduled_retrain" {
  count         = var.scheduled_retrain_rule_name != "" ? 1 : 0
  statement_id  = "AllowScheduledRetrainEvents"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.query_api.function_name
  principal     = "events.amazonaws.com"
  source_arn    = var.scheduled_retrain_rule_arn
}

resource "aws_lambda_permission" "curated_arrival" {
  count         = var.curated_arrival_rule_name != "" ? 1 : 0
  statement_id  = "AllowCuratedArrivalEvents"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.query_api.function_name
  principal     = "events.amazonaws.com"
  source_arn    = var.curated_arrival_rule_arn
}
