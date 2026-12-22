# D-011: dedicated VPC with public subnets and assign_public_ip so short demos
# skip the NAT Gateway hourly charge. Task ingress stays ALB-only.
resource "aws_vpc" "compute" {
  count                = var.enable_live_compute ? 1 : 0
  cidr_block           = local.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-compute-vpc"
  })
}

resource "aws_internet_gateway" "compute" {
  count  = var.enable_live_compute ? 1 : 0
  vpc_id = aws_vpc.compute[0].id
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-compute-igw"
  })
}

resource "aws_subnet" "public_a" {
  count                   = var.enable_live_compute ? 1 : 0
  vpc_id                  = aws_vpc.compute[0].id
  cidr_block              = local.public_cidrs[0]
  availability_zone       = data.aws_availability_zones.available[0].names[0]
  map_public_ip_on_launch = true
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-public-a"
  })
}

resource "aws_subnet" "public_b" {
  count                   = var.enable_live_compute ? 1 : 0
  vpc_id                  = aws_vpc.compute[0].id
  cidr_block              = local.public_cidrs[1]
  availability_zone       = data.aws_availability_zones.available[0].names[1]
  map_public_ip_on_launch = true
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-public-b"
  })
}

resource "aws_route_table" "public" {
  count  = var.enable_live_compute ? 1 : 0
  vpc_id = aws_vpc.compute[0].id
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-public-rt"
  })
}

resource "aws_route" "public_internet" {
  count                  = var.enable_live_compute ? 1 : 0
  route_table_id         = aws_route_table.public[0].id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.compute[0].id
}

resource "aws_route_table_association" "public_a" {
  count          = var.enable_live_compute ? 1 : 0
  subnet_id      = aws_subnet.public_a[0].id
  route_table_id = aws_route_table.public[0].id
}

resource "aws_route_table_association" "public_b" {
  count          = var.enable_live_compute ? 1 : 0
  subnet_id      = aws_subnet.public_b[0].id
  route_table_id = aws_route_table.public[0].id
}

resource "aws_security_group" "alb" {
  count       = var.enable_live_compute ? 1 : 0
  name        = "${local.name_prefix}-alb"
  description = "Internet-facing ALB for the query API."
  vpc_id      = aws_vpc.compute[0].id
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-alb"
  })
}

resource "aws_vpc_security_group_ingress_rule" "alb_http" {
  count             = var.enable_live_compute ? 1 : 0
  security_group_id = aws_security_group.alb[0].id
  description       = "HTTP from the internet to the ALB listener."
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 80
  to_port           = 80
  ip_protocol       = "tcp"
  tags              = local.tags
}

resource "aws_vpc_security_group_egress_rule" "alb_to_tasks" {
  count                        = var.enable_live_compute ? 1 : 0
  security_group_id            = aws_security_group.alb[0].id
  description                  = "Forward query API traffic to Fargate tasks."
  referenced_security_group_id = aws_security_group.tasks[0].id
  from_port                    = local.container_port
  to_port                      = local.container_port
  ip_protocol                  = "tcp"
  tags                         = local.tags
}

resource "aws_security_group" "tasks" {
  count       = var.enable_live_compute ? 1 : 0
  name        = "${local.name_prefix}-query-api-tasks"
  description = "Fargate tasks accept query API traffic only from the ALB."
  vpc_id      = aws_vpc.compute[0].id
  tags = merge(local.tags, {
    Name = "${local.name_prefix}-query-api-tasks"
  })
}

resource "aws_vpc_security_group_ingress_rule" "tasks_from_alb" {
  count                        = var.enable_live_compute ? 1 : 0
  security_group_id            = aws_security_group.tasks[0].id
  description                  = "Query API port 8000 from the ALB security group only."
  referenced_security_group_id = aws_security_group.alb[0].id
  from_port                    = local.container_port
  to_port                      = local.container_port
  ip_protocol                  = "tcp"
  tags                         = local.tags
}

resource "aws_vpc_security_group_egress_rule" "tasks_https" {
  count             = var.enable_live_compute ? 1 : 0
  security_group_id = aws_security_group.tasks[0].id
  description       = "HTTPS egress for ECR, CloudWatch Logs, Athena, Glue, and S3."
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
  tags              = local.tags
}
