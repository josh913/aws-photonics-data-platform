resource "aws_cloudwatch_log_group" "query_api" {
  count             = var.enable_live_compute ? 1 : 0
  name              = local.log_group_name
  retention_in_days = 14
  tags              = local.tags
}

resource "aws_ecs_cluster" "query_api" {
  count = var.enable_live_compute ? 1 : 0
  name  = local.cluster_name
  tags  = local.tags

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "query_api" {
  count                    = var.enable_live_compute ? 1 : 0
  family                   = local.service_name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = local.task_cpu
  memory                   = local.task_memory
  execution_role_arn       = aws_iam_role.execution[0].arn
  task_role_arn            = aws_iam_role.task[0].arn
  tags                     = local.tags

  container_definitions = jsonencode([
    {
      name      = local.container_name
      image     = local.container_image
      essential = true
      portMappings = [
        {
          containerPort = local.container_port
          hostPort      = local.container_port
          protocol      = "tcp"
        }
      ]
      environment = [
        { name = "ENVIRONMENT", value = var.environment },
        { name = "AWS_REGION", value = var.aws_region },
        { name = "ATHENA_DATABASE", value = var.glue_database_name },
        { name = "ATHENA_WORKGROUP", value = var.athena_workgroup },
        { name = "ATHENA_OUTPUT_LOCATION", value = local.athena_output },
        { name = "CURATED_BUCKET", value = var.curated_bucket_name },
        { name = "API_KEY_SSM_PARAM", value = var.api_key_ssm_param_name },
        { name = "ENABLE_LIVE_COMPUTE", value = var.enable_live_compute ? "true" : "false" },
        { name = "CV_INFERENCE_MODE", value = var.cv_inference_mode },
        { name = "SAGEMAKER_ENDPOINT_NAME", value = var.sagemaker_endpoint_name },
        { name = "SAGEMAKER_PIPELINE_NAME_TABULAR", value = var.sagemaker_pipeline_name_tabular },
        { name = "SAGEMAKER_PIPELINE_NAME_CV", value = var.sagemaker_pipeline_name_cv },
        { name = "SAGEMAKER_PIPELINE_NAME", value = var.sagemaker_pipeline_name_cv },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = aws_cloudwatch_log_group.query_api[0].name
          awslogs-region        = var.aws_region
          awslogs-stream-prefix = "query-api"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "query_api" {
  count                              = var.enable_live_compute ? 1 : 0
  name                               = local.service_name
  cluster                            = aws_ecs_cluster.query_api[0].id
  task_definition                    = aws_ecs_task_definition.query_api[0].arn
  desired_count                      = local.desired_count
  launch_type                        = "FARGATE"
  health_check_grace_period_seconds  = 30
  deployment_minimum_healthy_percent = 50
  deployment_maximum_percent         = 200
  tags                               = local.tags

  # D-011: failed deployments roll back instead of leaving a broken revision.
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = [aws_subnet.public_a[0].id, aws_subnet.public_b[0].id]
    security_groups  = [aws_security_group.tasks[0].id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.query_api[0].arn
    container_name   = local.container_name
    container_port   = local.container_port
  }

  depends_on = [
    aws_lb_listener.http,
    aws_iam_role_policy.execution,
    aws_iam_role_policy.task,
  ]

  lifecycle {
    ignore_changes = [desired_count]
  }
}
