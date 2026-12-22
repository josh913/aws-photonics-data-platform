resource "aws_appautoscaling_target" "ecs" {
  count              = var.enable_live_compute ? 1 : 0
  max_capacity       = local.max_capacity
  min_capacity       = local.min_capacity
  resource_id        = "service/${aws_ecs_cluster.query_api[0].name}/${aws_ecs_service.query_api[0].name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "cpu" {
  count              = var.enable_live_compute ? 1 : 0
  name               = "${local.name_prefix}-cpu-target"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs[0].resource_id
  scalable_dimension = aws_appautoscaling_target.ecs[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs[0].service_namespace

  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
    target_value       = 60
    scale_in_cooldown  = 60
    scale_out_cooldown = 60
  }
}

resource "aws_appautoscaling_policy" "alb_requests" {
  count              = var.enable_live_compute ? 1 : 0
  name               = "${local.name_prefix}-alb-request-target"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs[0].resource_id
  scalable_dimension = aws_appautoscaling_target.ecs[0].scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs[0].service_namespace

  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ALBRequestCountPerTarget"
      resource_label         = "${aws_lb.query_api[0].arn_suffix}/${aws_lb_target_group.query_api[0].arn_suffix}"
    }
    target_value       = 500
    scale_in_cooldown  = 60
    scale_out_cooldown = 60
  }
}

# D-011: scheduled scale-up for fab hours and scale-down after 19:00 Toronto.
resource "aws_appautoscaling_scheduled_action" "business_hours" {
  count              = var.enable_live_compute ? 1 : 0
  name               = "${local.name_prefix}-scale-up-business-hours"
  service_namespace  = aws_appautoscaling_target.ecs[0].service_namespace
  resource_id        = aws_appautoscaling_target.ecs[0].resource_id
  scalable_dimension = aws_appautoscaling_target.ecs[0].scalable_dimension
  schedule           = "cron(30 7 ? * MON-FRI *)"
  timezone           = "America/Toronto"

  scalable_target_action {
    min_capacity = 2
    max_capacity = local.max_capacity
  }
}

resource "aws_appautoscaling_scheduled_action" "off_hours" {
  count              = var.enable_live_compute ? 1 : 0
  name               = "${local.name_prefix}-scale-down-off-hours"
  service_namespace  = aws_appautoscaling_target.ecs[0].service_namespace
  resource_id        = aws_appautoscaling_target.ecs[0].resource_id
  scalable_dimension = aws_appautoscaling_target.ecs[0].scalable_dimension
  schedule           = "cron(0 19 ? * MON-FRI *)"
  timezone           = "America/Toronto"

  scalable_target_action {
    min_capacity = 1
    max_capacity = local.max_capacity
  }
}
