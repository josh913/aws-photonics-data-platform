output "name_prefix" {
  description = "Environment naming prefix (photonics-{env})."
  value       = local.name_prefix
}

output "tags" {
  description = "Merged tags including Environment, Project, and ManagedBy."
  value       = local.tags
}

output "api_base_url" {
  description = "HTTP API Gateway base URL for the query service."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "lambda_function_name" {
  description = "Query API Lambda function name."
  value       = aws_lambda_function.query_api.function_name
}

output "lambda_role_arn" {
  description = "Least-privilege Lambda execution role ARN."
  value       = aws_iam_role.query_api.arn
}

output "http_api_id" {
  description = "API Gateway HTTP API id."
  value       = aws_apigatewayv2_api.query.id
}

output "api_key_ssm_parameter_name" {
  description = "SSM parameter name that stores the query API X-API-Key. D-012"
  value       = aws_ssm_parameter.api_key.name
}

output "api_key_ssm_parameter_arn" {
  description = "SSM parameter ARN for the query API X-API-Key. The secret value is not exported. D-012"
  value       = aws_ssm_parameter.api_key.arn
}
