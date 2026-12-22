resource "aws_ecr_repository" "query_api" {
  count                = var.enable_live_compute ? 1 : 0
  name                 = local.ecr_repository
  image_tag_mutability = "MUTABLE"
  force_delete         = true
  tags                 = local.tags

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "query_api" {
  count      = var.enable_live_compute ? 1 : 0
  repository = aws_ecr_repository.query_api[0].name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep the latest 5 query API images."
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 5
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}
