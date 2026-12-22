provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.mandatory_tags
  }

  # D-001: set assume_role_arn to promote this root into a dedicated AWS
  # Organizations account. Leave unset for single-account use. Do not commit
  # account IDs or role ARNs that embed account IDs.
  dynamic "assume_role" {
    for_each = var.assume_role_arn == null || var.assume_role_arn == "" ? [] : [var.assume_role_arn]
    content {
      role_arn = assume_role.value
    }
  }
}
