resource "aws_lb" "query_api" {
  count              = var.enable_live_compute ? 1 : 0
  name               = local.alb_name
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb[0].id]
  subnets            = [aws_subnet.public_a[0].id, aws_subnet.public_b[0].id]
  tags               = local.tags
}

resource "aws_lb_target_group" "query_api" {
  count       = var.enable_live_compute ? 1 : 0
  name        = local.target_group
  port        = local.container_port
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.compute[0].id
  tags        = local.tags

  health_check {
    enabled             = true
    path                = "/health"
    protocol            = "HTTP"
    matcher             = "200"
    interval            = 15
    healthy_threshold   = 2
    unhealthy_threshold = 2
    timeout             = 5
  }

  deregistration_delay = 30
}

resource "aws_lb_listener" "http" {
  count             = var.enable_live_compute ? 1 : 0
  load_balancer_arn = aws_lb.query_api[0].arn
  port              = 80
  protocol          = "HTTP"
  tags              = local.tags

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.query_api[0].arn
  }
}
