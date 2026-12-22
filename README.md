# AWS Photonics Data & ML Platform

Practice platform for photonic wafer and die optical-test data: ingest, catalog, query, serve, and train models on AWS with a Python + Terraform + SQL stack.

This repository is at **v0.5.2**. It moves SageMaker Pipeline `PropertyFiles` onto the Evaluate Processing step so `CreatePipeline` accepts the `2020-12-01` definition (`D-013`). v0.5.1 fixed Terraform plan for EventBridge Lambda permissions by counting on plan-time-known rule names instead of apply-time rule ARNs (`D-013`). v0.5.0 added SageMaker Pipelines for tabular yield anomaly detection and CV wafer-die defect classification, dual-mode `/v1/cv/predict` inference, a drift monitor, and retrain triggers (`D-013`). Idle `dev` stays at $0.00/hr: local CV inference runs in pure Python, SageMaker endpoints stay gated, and scheduled retrain rules stay disabled. v0.4.2 defaults Lambda reserved concurrency to `null` in `dev` and `test` so accounts with AWS's 10-execution regional quota can apply, while `prod` still sets `reserved_concurrent_executions = 5` (`D-012`). v0.4.1 hardened the public Query API against abuse and denial-of-wallet attacks with API Gateway throttling, a Lambda reserved-concurrency ceiling, and `X-API-Key` authentication backed by SSM Parameter Store (`D-012`). v0.4.0 added auto-scaling and self-healing ECS Fargate compute behind an ALB, gated by `enable_live_compute` (`D-011`). v0.3.0 added a FastAPI query and access REST API with allowlisted Athena named queries (`D-010`), packaged for Lambda + HTTP API Gateway (~$0 live in `dev`) and as a Docker image for ECS. v0.2.2 packaged the Glue Python Shell ETL library as a wheel, stored Glue scripts in a dedicated `photonics-{env}-artifacts` bucket, and added the injected `wafer_lot` filter to Athena named queries (`D-009`). v0.2.1 added a manual GitHub Actions Web UI workflow for Terraform plan, apply, and destroy using keyless AWS OIDC. v0.2.0 added the serverless data platform: a synthetic optical-test generator, schema contract and quarantine ETL, Athena query builders, and the `data-lake` Terraform module for S3, Glue, and Athena.

## Architecture summary

The system has four layers:

1. **Data Source** — synthetic photonic wafer/die optical tests (lot, die X/Y, insertion loss, return loss, wavelength, pass/fail, defect class), with a path for later fab or lab feeds.
2. **Serverless Data Platform** — S3 raw and curated zones, Glue Catalog and ETL, and Athena for SQL over partitioned Parquet.
3. **Query & Inference API** — FastAPI packaged for Lambda + HTTP API Gateway (~$0 live) and for ECS Fargate behind an ALB when live compute is enabled.
4. **ML & Computer Vision Pipeline** — SageMaker Pipelines for tabular yield anomaly detection and CV wafer-die defect classification, with registry, retrain triggers, and a `/v1/cv/predict` inference path.

See [`docs/architecture/overview.md`](docs/architecture/overview.md) for the Mermaid diagram and the AWS Organizations multi-account upgrade path. Architecture decisions are logged in [`docs/decisions.md`](docs/decisions.md).

## Multi-environment strategy

Terraform is split into reusable modules and isolated environment roots:

```
infra/
  modules/
    data-lake/
    query-api/
    compute-service/
    ml-pipeline/
  envs/
    dev/
    test/
    prod/
```

- Default region is `ca-central-1` (`D-003`).
- Resource names use the prefix `photonics-{env}-*`.
- Every resource carries the tags `Environment`, `Project`, and `ManagedBy`.
- Remote state keys are isolated per environment: `state/{env}/terraform.tfstate`.
- The same layout upgrades to separate AWS Organizations accounts by setting an `assume_role` ARN per environment in `providers.tf` (`D-001`).

`dev`, `test`, and `prod` each call the data-lake, query-api, compute-service, and ml-pipeline modules. Copy `backend.hcl.example` to `backend.hcl` when you are ready to configure remote state. Remote state uses native S3 locking (`use_lockfile = true`, `D-008`); a DynamoDB lock table is not required. Do not commit `backend.hcl`, `*.tfvars` local overrides, AWS account IDs, or state files.

## Cost guardrails

Live `dev` spend is intended to stay near $0 by using serverless services (S3, Glue Catalog, Athena, Lambda, HTTP API Gateway, EventBridge). Hourly resources (ALB, ECS Fargate, NAT Gateway, SageMaker endpoints) are gated by `enable_live_compute` (`D-002`):

| Environment | `enable_live_compute` default |
|-------------|-------------------------------|
| `dev`       | `false`                       |
| `test`      | `false`                       |
| `prod`      | `true`                        |

Keep `enable_live_compute = false` in `dev` and `test` unless you are running a short, intentional live demo and will tear the hourly resources back down. When the flag is `false`, the compute-service module creates zero hourly resources so idle `dev` stays at $0.00/hr (`D-011`). SageMaker endpoints are created only when live compute is on **and** `sagemaker_model_image_uri` is set, so `dev` apply succeeds without a pre-trained model artifact (`D-013`).

Scheduled Glue ETL is gated separately by `enable_scheduled_etl` (`D-007`). Scheduled and S3-event retrain rules use `enable_scheduled_retrain` (`D-013`):

| Environment | `enable_scheduled_etl` / `enable_scheduled_retrain` default |
|-------------|-------------------------------|
| `dev`       | `false`                       |
| `test`      | `false`                       |
| `prod`      | `true`                        |

## Data generator and ETL

```bash
python -m photonics_platform.data_gen --output ./lake --lots 1 --ingest-date 2026-12-22
python -m photonics_platform.etl --RAW_URI ./lake --CURATED_URI ./lake --QUARANTINE_URI ./lake
```

Raw JSONL lands under `raw/optical_tests/ingest_date=YYYY-MM-DD/wafer_lot=LOT-XXX/`. Curated Parquet lands under `curated/optical_tests/test_date=YYYY-MM-DD/wafer_lot=LOT-XXX/` (`D-005`). Invalid rows go to `quarantine/optical_tests/...` with an `error_reason`. If more than 20% of a batch fails validation, the entire batch is quarantined (`D-006`).

Study the contract and routing rules in:

- [`src/photonics_platform/etl/schema.py`](src/photonics_platform/etl/schema.py)
- [`src/photonics_platform/etl/quarantine.py`](src/photonics_platform/etl/quarantine.py)

## Query API

The FastAPI service lives in [`src/photonics_platform/api/`](src/photonics_platform/api/). OpenAPI docs are at `/docs`. Athena access uses allowlisted named templates only (`D-010`). `/health` and `/docs` stay unauthenticated. Every `/v1/*` route requires `X-API-Key` (`D-012`).

```bash
export PHOTONICS_API_KEY=local-dev-key
uvicorn photonics_platform.api.app:app --reload --port 8000
```

After Terraform apply, retrieve the environment key from SSM Parameter Store (the value is not a Terraform output):

```bash
API_KEY=$(aws ssm get-parameter \
  --name "/photonics/dev/query-api/api-key" \
  --with-decryption \
  --query Parameter.Value \
  --output text)
curl -H "X-API-Key: ${API_KEY}" "$(terraform -chdir=infra/envs/dev output -raw api_base_url)/v1/wafers"
```

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Status, version `0.5.2`, environment, Athena database, and workgroup |
| `GET` | `/v1/wafers` | Wafer lots discovered from curated S3 prefixes ($0 Athena scan) |
| `GET` | `/v1/wafers/{lot_id}/yield` | Yield summary for a validated `lot_id` |
| `GET` | `/v1/defects/summary?wafer_lot=LOT-001` | Defect-class breakdown |
| `POST` | `/v1/queries/athena` | Named-query runner (`wafer_yield_by_lot`, `defect_summary`, `insertion_loss_outliers`) |
| `POST` | `/v1/cv/predict` | CV wafer-die defect classification (`local` or `sagemaker`) |
| `POST` | `/v1/ml/drift-check` | Drift report for a batch summary versus baseline stats |
| `POST` | `/v1/ml/retrain` | Manual retrain trigger (`tabular` or `cv`; `dry_run` defaults to `true`) |

`lot_id` and `wafer_lot` must match `^[A-Za-z0-9_-]{1,64}$` because `wafer_lot` partition projection is injected (`D-005`). The API rejects raw SQL strings. Pass `-H "X-API-Key: ..."` on every `/v1/*` call.

Build the Lambda zip with `python3 scripts/build_api_lambda.py`. The zip stays lightweight: core runtime dependencies do not include torch, scikit-learn, or scipy. The Docker image is the ECS packaging path:

```bash
docker build -t photonics-query-api:0.5.2 .
```

## ML pipelines and CV inference

Pipeline definitions live in [`src/photonics_platform/ml/pipeline.py`](src/photonics_platform/ml/pipeline.py). Each workload runs Preprocess → Train → Evaluate → Conditional Model Registry. Local CV inference (`CV_INFERENCE_MODE=local`) is the `dev` default. SageMaker Runtime is used when `CV_INFERENCE_MODE=sagemaker` and `SAGEMAKER_ENDPOINT_NAME` is configured (`D-013`).

```bash
curl -H "X-API-Key: ${API_KEY}" -H "Content-Type: application/json" \
  -d '{"wafer_lot":"LOT-001","die_x":3,"die_y":4,"insertion_loss_db":1.2,"return_loss_db":45.0,"contrast_score":0.82,"edge_gradient":0.11,"spot_density":0.04}' \
  "$(terraform -chdir=infra/envs/dev output -raw api_base_url)/v1/cv/predict"
```

## Live ECS compute

When `enable_live_compute = true`, `infra/modules/compute-service/` creates a dedicated VPC, internet-facing ALB, ECR repository `photonics-{env}-query-api`, and an ECS Fargate service with two tasks, CPU and request-count target tracking, Toronto business-hours schedules, a deployment circuit breaker, and CloudWatch alarms (`D-011`). Demo networking uses public subnets and `assign_public_ip = true` so a short run does not pay for a NAT Gateway. Production hardening moves tasks to private subnets with NAT or VPC endpoints.

Push the query API image with [`.github/workflows/build-and-push-image.yml`](.github/workflows/build-and-push-image.yml) (`workflow_dispatch`, keyless OIDC via `AWS_DEPLOY_ROLE_ARN`). Then verify the ALB and self-healing replacement:

```bash
python3 scripts/verify_self_healing.py \
  --alb-dns "$(terraform -chdir=infra/envs/prod output -raw alb_dns_name)" \
  --api-key "${API_KEY}"
python3 scripts/verify_self_healing.py \
  --alb-dns "$(terraform -chdir=infra/envs/prod output -raw alb_dns_name)" \
  --api-key "${API_KEY}" \
  --kill-one-task \
  --cluster "$(terraform -chdir=infra/envs/prod output -raw ecs_cluster_name)" \
  --service "$(terraform -chdir=infra/envs/prod output -raw ecs_service_name)"
```

## Local checks

### Terraform

Install Terraform 1.6+ and run format plus validate. These commands do not need AWS credentials and do not create resources:

```bash
terraform fmt -check -recursive infra
python3 scripts/build_api_lambda.py --stub

for env in dev test prod; do
  terraform -chdir="infra/envs/${env}" init -backend=false
  terraform -chdir="infra/envs/${env}" validate
done
```

Do not run `terraform apply` from a coding agent. Apply is an operator action after remote state and credentials are configured.

### Python

Python 3.11+ is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check .
pytest
```

## CI

GitHub Actions runs on pull requests and pushes to `main` with zero AWS credentials:

- `terraform fmt -check -recursive infra`
- `terraform init -backend=false` and `terraform validate` for `dev`, `test`, and `prod`
- `ruff check` and `pytest`

## Deploying via GitHub Actions Web UI

Manual environment deploys use [`.github/workflows/deploy-infra.yml`](.github/workflows/deploy-infra.yml) (`D-008`). The workflow runs only from the Actions **Run workflow** button.

1. Create a GitHub OIDC IAM role in the target account. Trust only this repository, and store the role ARN in the repository secret `AWS_DEPLOY_ROLE_ARN`. Do not commit the ARN or any AWS account ID.
2. Store the remote-state bucket name in the repository secret `TF_STATE_BUCKET`.
3. In GitHub, open **Actions → Deploy infrastructure → Run workflow**.
4. Choose `environment` (`dev`, `test`, or `prod`) and `action` (`plan`, `apply`, or `destroy`). The default action is `plan`.
5. Leave `enable_live_compute` and `enable_scheduled_etl` on `default` to use that environment's `terraform.tfvars.example` values, or override either flag with `false` or `true`.

The job assumes the deploy role in `ca-central-1`, builds the Glue Python Shell wheel with `scripts/build_glue_wheel.py` (`D-009`) and the query API Lambda zip with `scripts/build_api_lambda.py` (`D-010`), initializes S3 state at `state/{env}/terraform.tfstate` with `use_lockfile=true`, then runs the selected Terraform action. Pull-request CI stays credential-free and writes a Lambda zip stub so Terraform validate does not need pip downloads.

## Roadmap

| Version | Focus |
|---------|--------|
| v0.1.0  | Repo foundation, multi-env Terraform skeleton, CI, architecture docs |
| v0.2.0  | Serverless data platform (S3 + Glue + Athena), synthetic wafer data, ETL and quarantine |
| v0.2.1  | Manual GitHub Actions Web UI Terraform deploys with AWS OIDC |
| v0.2.2  | Glue wheel packaging, dedicated artifacts bucket, Athena partition filter |
| v0.3.0  | FastAPI query and access REST API |
| v0.4.0  | Auto-scaling and self-healing ECS compute, gated by `enable_live_compute` |
| v0.4.1  | API security and denial-of-wallet hardening |
| v0.4.2  | Default Lambda reserved concurrency to null in `dev`/`test` |
| v0.5.0  | SageMaker Pipelines, CV inference API |
| v0.5.1  | Fix EventBridge Lambda permission count in query-api Terraform |
| v0.5.2  | Move SageMaker Pipeline PropertyFiles to the Processing step |
