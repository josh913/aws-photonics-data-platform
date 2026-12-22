terraform {
  # Partial backend config. Copy backend.hcl.example to backend.hcl and pass
  # -backend-config=backend.hcl when initializing remote state. CI uses
  # terraform init -backend=false and never talks to S3.
  backend "s3" {}
}
