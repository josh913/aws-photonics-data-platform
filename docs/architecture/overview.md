# Architecture overview

This document describes the target AWS Photonics Data & ML Platform and the v0.1.0 infrastructure skeleton. v0.1.0 defines layout, naming, tags, environment defaults, and CI. It does not create AWS resources.

Default region: `ca-central-1` (`D-003`).  
Stack: Python, Terraform, and SQL (`D-004`).

## Target architecture

```mermaid
flowchart TB
  subgraph layer1["1. Data Source"]
    synth["Synthetic photonic wafer and die optical tests"]
    feeds["Future fab and lab feeds"]
  end

  subgraph layer2["2. Serverless Data Platform"]
    raw["S3 raw zone<br/>photonics-env-raw"]
    glue["Glue Catalog and ETL"]
    curated["S3 curated Parquet<br/>photonics-env-curated"]
    athena["Athena workgroup and named queries"]
  end

  subgraph layer3["3. Query and Inference API"]
    fastapi["FastAPI query and inference service"]
    lambda["Lambda and HTTP API Gateway<br/>~$0 live path"]
    ecs["ALB and ECS Fargate<br/>enable_live_compute"]
  end

  subgraph layer4["4. ML and Computer Vision Pipeline"]
    pipeline["SageMaker Pipeline<br/>preprocess, train, evaluate"]
    registry["Conditional model registry"]
    cv["CV wafer-die defect inference<br/>/v1/cv/predict"]
  end

  synth --> raw
  feeds --> raw
  raw --> glue
  glue --> curated
  curated --> athena
  athena --> fastapi
  fastapi --> lambda
  fastapi --> ecs
  curated --> pipeline
  pipeline --> registry
  registry --> cv
  cv --> fastapi
```

### Layer notes

1. **Data Source.** Optical test records include wafer lot, die X/Y, insertion loss (dB), return loss (dB), wavelength (nm), pass/fail, and defect class. v0.2.0 adds the synthetic generator and partitioned Parquet writes.
2. **Serverless Data Platform.** Raw and curated S3 buckets, Glue Catalog tables and ETL, and an Athena workgroup with a bytes-scanned cutoff. These services are the ~$0 live path.
3. **Query & Inference API.** FastAPI serves wafer, yield, defect, Athena query, and later CV routes. Lambda + HTTP API Gateway is the default live path. ALB + ECS Fargate reuse the same container when `enable_live_compute` is true.
4. **ML & Computer Vision Pipeline.** SageMaker Pipelines cover tabular yield anomaly detection and CV defect classification, with evaluation, conditional registry, retrain triggers, and dual SageMaker / local inference modes.

## Terraform layout

```
infra/
  modules/data-lake/         # S3, Glue, Athena (v0.2.0)
  modules/compute-service/   # ALB, ECS Fargate, scaling (v0.4.0)
  modules/ml-pipeline/       # SageMaker pipeline and endpoints (v0.5.0)
  envs/dev|test|prod/        # Isolated roots calling all three modules
```

Each environment root:

- Defaults the AWS provider region to `ca-central-1`.
- Passes `environment`, region, tags, and `enable_live_compute` into every module.
- Uses remote state key `state/{env}/terraform.tfstate` (see `backend.hcl.example`).
- Names resources `photonics-{env}-*` and applies tags `Environment`, `Project`, and `ManagedBy` (`D-001`).

### Cost guardrail

`enable_live_compute` gates hourly resources (`D-002`):

| Environment | Default |
|-------------|---------|
| `dev` | `false` |
| `test` | `false` |
| `prod` | `true` |

## Multi-account upgrade path

The v0.1.0 layout is single-account safe: one AWS account can host `dev`, `test`, and `prod` because names, tags, and state keys are environment-scoped.

The same layout upgrades to separate AWS Organizations accounts by adding an `assume_role` ARN per environment in that environment's `providers.tf` (`D-001`). Modules, naming, tags, and state key shape stay the same.

1. Create one AWS Organizations account per environment (`dev`, `test`, `prod`).
2. In each environment account, create a deployment IAM role that trusts the operator or CI principal.
3. In `infra/envs/{env}/providers.tf`, set the environment role ARN. Either assign `assume_role_arn` or add the block explicitly:

```hcl
provider "aws" {
  region = var.aws_region

  assume_role {
    role_arn = var.assume_role_arn
  }
}
```

4. Point that environment's `backend.hcl` at the state bucket for the target account (or a shared state account) and keep the key `state/{env}/terraform.tfstate`.
5. Leave module source paths unchanged.

Do not commit AWS account IDs or role ARNs that embed account IDs. Supply `assume_role_arn` through local, uncommitted configuration.

Until that upgrade, leave `assume_role_arn` unset so each root uses the caller's current account credentials.
