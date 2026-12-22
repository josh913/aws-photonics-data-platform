# Architecture overview

This document describes the target AWS Photonics Data & ML Platform. v0.2.0 implements the serverless data platform: synthetic optical-test ingest, S3 raw/curated/quarantine layout, Glue Catalog and ETL, and Athena. v0.2.1 adds a manual GitHub Actions Web UI path for Terraform deploys (`D-008`). v0.2.2 packages the Glue ETL library as a wheel, stores job artifacts in a dedicated bucket, and keeps Athena named queries compatible with injected `wafer_lot` projection (`D-009`). v0.3.0 adds the FastAPI query and access REST API on Lambda + HTTP API Gateway, plus a Docker image for ECS (`D-010`). v0.4.0 runs that image on auto-scaling, self-healing ECS Fargate behind an ALB when `enable_live_compute` is true (`D-011`). v0.4.1 adds API Gateway throttling, a Lambda reserved-concurrency ceiling, and SSM-backed `X-API-Key` authentication on `/v1/*` (`D-012`). v0.4.2 defaults Lambda reserved concurrency to `null` in `dev` and `test` so newly opened accounts with a 10-execution regional quota can apply, while `prod` still sets `reserved_concurrent_executions = 5` (`D-012`).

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
    artifacts["S3 artifacts<br/>photonics-env-artifacts"]
    quarantine["S3 quarantine prefix<br/>quarantine/optical_tests"]
    glue["Glue Catalog and ETL"]
    curated["S3 curated Parquet<br/>photonics-env-curated"]
    athena["Athena workgroup and named queries"]
  end

  subgraph layer3["3. Query and Inference API"]
    fastapi["FastAPI query and inference service"]
    lambda["Lambda and HTTP API Gateway<br/>~$0 live path"]
    artifactsApi["Lambda zip in<br/>photonics-env-artifacts"]
    ecr["ECR<br/>photonics-env-query-api"]
    ecs["ALB and ECS Fargate<br/>enable_live_compute"]
  end

  subgraph layer4["4. ML and Computer Vision Pipeline"]
    pipeline["SageMaker Pipeline<br/>preprocess, train, evaluate"]
    registry["Conditional model registry"]
    cv["CV wafer-die defect inference<br/>/v1/cv/predict"]
  end

  synth --> raw
  feeds --> raw
  artifacts --> glue
  raw --> glue
  glue --> curated
  glue --> quarantine
  curated --> athena
  curated --> fastapi
  athena --> fastapi
  artifactsApi --> lambda
  fastapi --> lambda
  fastapi --> ecs
  ecr --> ecs
  curated --> pipeline
  pipeline --> registry
  registry --> cv
  cv --> fastapi
```

### Layer notes

1. **Data Source.** Optical test records include wafer lot, die X/Y, insertion loss (dB), return loss (dB), wavelength (nm), pass/fail, defect class, and a UTC `measured_at` timestamp. The v0.2.0 generator writes raw JSONL under `raw/optical_tests/ingest_date=.../wafer_lot=.../` (`D-005`).
2. **Serverless Data Platform.** Raw, curated, artifacts, and Athena-results buckets; Glue Catalog with partition projection; a Python Shell ETL job that installs `photonics_platform` from a wheel on the artifacts bucket; and an Athena workgroup with a bytes-scanned cutoff. Named queries filter `wafer_lot` because that partition uses injected projection (`D-005`, `D-009`). Row-level quarantine and the >20% batch fail-fast rule live in the ETL library (`D-006`). Scheduled ETL is off in `dev`/`test` (`D-007`). These services are the ~$0 live path.
3. **Query & Inference API.** FastAPI serves `/health`, `/v1/wafers`, yield, defect summary, and allowlisted Athena named queries (`D-010`). Wafer listing uses S3 prefixes under `curated/optical_tests/`. Lambda + HTTP API Gateway is the default live path; the Lambda zip is stored in `photonics-{env}-artifacts`. HTTP API Gateway throttles the `$default` stage at 5 req/s with burst 10. `dev` and `test` leave Lambda concurrency unreserved and rely on AWS's 10-execution regional quota; `prod` sets `reserved_concurrent_executions = 5`. `/v1/*` requires `X-API-Key` loaded from SSM Parameter Store (`D-012`). `/health` and `/docs` stay unauthenticated. When `enable_live_compute` is true, the same container runs on ECS Fargate behind an internet-facing ALB, with two desired tasks, CPU and request-count scaling, Toronto business-hours schedules, a deployment circuit breaker, and `/health` replacement (`D-011`). The ECS task role reads the same SSM API key. Demo tasks use public subnets to avoid NAT Gateway cost; production hardening uses private subnets with NAT or VPC endpoints.
4. **ML & Computer Vision Pipeline.** SageMaker Pipelines cover tabular yield anomaly detection and CV defect classification, with evaluation, conditional registry, retrain triggers, and dual SageMaker / local inference modes.

## Terraform layout

```
infra/
  modules/data-lake/         # S3, Glue, Athena, scheduled ETL toggle (v0.2.0)
  modules/query-api/         # Lambda, HTTP API Gateway, throttling, SSM API key (v0.4.2)
  modules/compute-service/   # VPC, ALB, ECR, ECS Fargate, scaling, alarms (v0.4.0)
  modules/ml-pipeline/       # SageMaker pipeline and endpoints (v0.5.0)
  envs/dev|test|prod/        # Isolated roots calling all four modules
```

Each environment root:

- Defaults the AWS provider region to `ca-central-1`.
- Passes `environment`, region, tags, `enable_live_compute`, and `enable_scheduled_etl` into the data-lake module.
- Uses remote state key `state/{env}/terraform.tfstate` (see `backend.hcl.example`).
- Locks remote state with native S3 lockfiles (`use_lockfile = true`, `D-008`).
- Names resources `photonics-{env}-*` and applies tags `Environment`, `Project`, and `ManagedBy` (`D-001`).

### Cost guardrail

`enable_live_compute` gates hourly resources (`D-002`, `D-011`). When the flag is false, compute-service creates zero ALB, ECS, ECR, VPC, or alarm resources:

| Environment | Default |
|-------------|---------|
| `dev` | `false` |
| `test` | `false` |
| `prod` | `true` |

### Scheduled ETL guardrail

`enable_scheduled_etl` gates the Glue scheduled trigger (`D-007`):

| Environment | Default |
|-------------|---------|
| `dev` | `false` |
| `test` | `false` |
| `prod` | `true` |

### Manual GitHub Actions deploys

Operators plan, apply, or destroy an environment from the GitHub Actions Web UI (`D-008`). The workflow authenticates with OIDC, reads the state bucket from a repository secret, and never stores long-lived AWS keys in GitHub. Pull-request CI continues to run `terraform init -backend=false` with zero AWS credentials.

## Lake layout and quarantine

Raw, curated, and quarantine objects follow `D-005`. Glue job scripts and the ETL wheel live in `photonics-{env}-artifacts` so trusted code stays off the untrusted raw zone (`D-009`). The ETL validates each row against the schema contract. Bad rows go to quarantine with an `error_reason`. If more than 20% of a batch fails, the whole batch is quarantined and Curated is left unchanged (`D-006`). Read `src/photonics_platform/etl/schema.py` and `src/photonics_platform/etl/quarantine.py` for the implementation.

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
