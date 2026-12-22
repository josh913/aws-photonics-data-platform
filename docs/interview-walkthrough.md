# Interview walkthrough

Senior-engineer notes for walking through the AWS Photonics Data & ML Platform at **v0.5.0**. Default region is `ca-central-1` (`D-003`). Idle `dev` is designed to stay at **$0.00/hr**.

## 1. End-to-end architecture and data flow

The platform has four layers.

1. **Data source.** A synthetic generator writes photonic wafer/die optical tests: `wafer_lot`, die X/Y, `insertion_loss_db`, `return_loss_db`, `wavelength_nm`, pass/fail, and defect class.
2. **Serverless data platform.** Raw JSONL lands in `photonics-{env}-raw` under `raw/optical_tests/ingest_date=.../wafer_lot=.../` (`D-005`). Glue Python Shell ETL installs `photonics_platform` from a wheel on `photonics-{env}-artifacts` (`D-009`), writes curated Parquet to `photonics-{env}-curated`, and sends bad rows to `quarantine/` (`D-006`). Athena uses partition projection on `test_date` and injected `wafer_lot`.
3. **Query and inference API.** FastAPI is packaged as a lightweight Lambda zip behind HTTP API Gateway for the ~$0 path, and as a Docker image on ECS Fargate behind an ALB when `enable_live_compute` is true (`D-010`, `D-011`). `/v1/*` requires `X-API-Key` from SSM Parameter Store. API Gateway throttles the `$default` stage (`D-012`).
4. **ML and computer vision.** SageMaker Pipelines cover tabular yield anomaly detection and CV wafer-die defect classification. Each pipeline runs **Preprocess → Train → Evaluate → Conditional Model Registry**. `/v1/cv/predict` serves dual-mode inference. `/v1/ml/drift-check` and `/v1/ml/retrain` close the retrain loop (`D-013`).

GitHub Actions deploys infrastructure with keyless OIDC (`D-008`). Pull-request CI stays credential-free.

```
S3 raw → Glue ETL wheel → S3 curated / quarantine
                      → Athena partition projection
                      → FastAPI (Lambda + HTTP API, or ECS Fargate + ALB)
                      → SageMaker Pipelines → model package group
                      → /v1/cv/predict (local heuristic or SageMaker endpoint)
```

## 2. Key architecture tradeoffs (`D-001` through `D-013`)

| Decision | Tradeoff |
|----------|----------|
| `D-001` | Isolated `dev`/`test`/`prod` roots and `photonics-{env}-*` names now; `assume_role` later for Organizations accounts. |
| `D-002` / `D-011` | Hourly ALB, ECS, NAT, and SageMaker endpoints stay behind `enable_live_compute`. `dev` and `test` default false so idle cost is ~$0. |
| `D-003` | One region, `ca-central-1`, for providers, backends, and docs. |
| `D-004` | Python + Terraform + SQL. No second application language. |
| `D-005` / `D-006` | Stable lake layout, idempotent curated writes, row-level quarantine, >20% batch fail-fast. |
| `D-007` | Scheduled Glue ETL and scheduled retrain stay off in `dev`/`test`. |
| `D-008` | Manual Web UI deploys use GitHub OIDC. No long-lived AWS keys in GitHub. Native S3 lockfiles, no DynamoDB. |
| `D-009` | Glue needs a wheel, not a zip. Artifacts live in a dedicated bucket. |
| `D-010` | Allowlisted Athena templates only. Dual packaging: Lambda zip and Docker. |
| `D-011` | Demo ECS uses public subnets and public IPs to avoid NAT Gateway cost. Production hardening moves tasks to private subnets with NAT or VPC endpoints. |
| `D-012` | Denial-of-wallet controls at $0 extra monthly cost: SSM `X-API-Key`, API Gateway throttling (5 req/s, burst 10), regional Lambda quota in `dev`/`test`, reserved concurrency 5 in `prod`. |
| `D-013` | Dual-mode CV inference: pure-Python local heuristic on Lambda; SageMaker Runtime only when an endpoint exists. Drift uses z-score, defect-rate delta, and PSI. Pipelines, IAM, model package group, and EventBridge rules are $0/mo. Endpoints are created only when live compute is on **and** an image URI is provided, so `dev` apply needs no pre-trained artifact. |

**~$0 serverless `dev` vs `enable_live_compute` `prod`.** Serverless S3, Glue Catalog, Athena, Lambda, HTTP API Gateway, SSM Standard parameters, SageMaker Pipeline definitions, and disabled EventBridge rules keep idle `dev` at $0.00/hr. `prod` turns on ECS and scheduled jobs. SageMaker endpoints still wait for an explicit image URI.

**Public-subnet demo vs private-subnet prod hardening.** Public subnets avoid ~$32/month NAT during a short demo. Production should place tasks in private subnets.

**API denial-of-wallet.** `/health` and `/docs` stay open. Every `/v1/*` route, including `/v1/cv/predict`, `/v1/ml/drift-check`, and `/v1/ml/retrain`, requires `X-API-Key`.

**Repo scaling.** v0.5.0 is a single-package repo. The next scale step is an independent-packages monorepo (ETL wheel, API, ML) or a polyrepo per runtime, keeping the same Terraform module boundaries.

**Lambda zip weight.** Core runtime dependencies stay `boto3`, `pyarrow`, FastAPI, Mangum, Pydantic, and Uvicorn. Local CV inference and drift detection are pure Python. Torch, scikit-learn, and scipy stay out of the Lambda zip.

## 3. Live verification commands

Retrieve the API key after apply (the value is not a Terraform output):

```bash
API_KEY=$(aws ssm get-parameter \
  --name "/photonics/dev/query-api/api-key" \
  --with-decryption \
  --query Parameter.Value \
  --output text)
API_BASE=$(terraform -chdir=infra/envs/dev output -raw api_base_url)
```

Glue ETL, Athena, and the query API:

```bash
aws glue start-job-run --job-name photonics-dev-optical-etl
aws athena start-query-execution \
  --work-group photonics-dev-athena \
  --query-string "SELECT wafer_lot, count(*) FROM optical_tests WHERE wafer_lot = 'LOT-001' GROUP BY wafer_lot"
curl -sS "${API_BASE}/health"
curl -sS -H "X-API-Key: ${API_KEY}" "${API_BASE}/v1/wafers"
```

CV inference, drift, and retrain (dry-run by default):

```bash
curl -sS -H "X-API-Key: ${API_KEY}" -H "Content-Type: application/json" \
  -d '{"wafer_lot":"LOT-001","die_x":3,"die_y":4,"insertion_loss_db":1.2,"return_loss_db":45.0,"contrast_score":0.82,"edge_gradient":0.11,"spot_density":0.04}' \
  "${API_BASE}/v1/cv/predict"

curl -sS -H "X-API-Key: ${API_KEY}" -H "Content-Type: application/json" \
  -d '{"batch":{"insertion_loss_mean":1.9,"insertion_loss_std":0.2,"defect_rate":0.18},"baseline":{"insertion_loss_mean":1.2,"insertion_loss_std":0.15,"defect_rate":0.05}}' \
  "${API_BASE}/v1/ml/drift-check"

curl -sS -H "X-API-Key: ${API_KEY}" -H "Content-Type: application/json" \
  -d '{"workload":"cv","reason":"manual interview check","dry_run":true}' \
  "${API_BASE}/v1/ml/retrain"
```

ECS self-healing, when live compute is on:

```bash
python3 scripts/verify_self_healing.py \
  --alb-dns "$(terraform -chdir=infra/envs/prod output -raw alb_dns_name)" \
  --api-key "${API_KEY}"
```

## 4. AI-agent engineering discipline

- Land work as small incremental PRs that match the roadmap version (`v0.1.0` through `v0.5.0`).
- Keep CI credential-free: `terraform fmt`, `terraform validate` for all three environments, `ruff`, and `pytest`.
- Record architecture choices in `docs/decisions.md` with stable `D-` IDs. Code comments cite those IDs.
- Deploy with keyless GitHub OIDC. Coding agents do not run `terraform apply` or `terraform destroy`.
- Never commit account IDs, API keys, `backend.hcl`, or state files.
- Keep `enable_live_compute` and scheduled jobs false in `dev`/`test` unless an operator is running a short, intentional demo.
