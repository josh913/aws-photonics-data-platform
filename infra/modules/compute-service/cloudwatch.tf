resource "aws_cloudwatch_metric_alarm" "unhealthy_hosts" {
  count               = var.enable_live_compute ? 1 : 0
  alarm_name          = "${local.name_prefix}-unhealthy-hosts"
  alarm_description   = "Query API target group has one or more unhealthy hosts."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "UnHealthyHostCount"
  namespace           = "AWS/ApplicationELB"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0
  treat_missing_data  = "notBreaching"
  tags                = local.tags

  dimensions = {
    LoadBalancer = aws_lb.query_api[0].arn_suffix
    TargetGroup  = aws_lb_target_group.query_api[0].arn_suffix
  }
}

resource "aws_cloudwatch_metric_alarm" "target_5xx" {
  count               = var.enable_live_compute ? 1 : 0
  alarm_name          = "${local.name_prefix}-target-5xx"
  alarm_description   = "Query API targets returned one or more HTTP 5XX responses."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "HTTPCode_Target_5XX_Count"
  namespace           = "AWS/ApplicationELB"
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  treat_missing_data  = "notBreaching"
  tags                = local.tags

  dimensions = {
    LoadBalancer = aws_lb.query_api[0].arn_suffix
    TargetGroup  = aws_lb_target_group.query_api[0].arn_suffix
  }
}
