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
