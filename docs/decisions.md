# Architecture decisions

Key platform decisions are recorded here with stable `D-` IDs. Code comments should cite these IDs rather than naming people.

## D-001 — Multi-environment Terraform strategy and AWS Organizations upgrade path

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** The platform needs isolated `dev`, `test`, and `prod` deployments. The first environments may share a single AWS account, and later environments may move into separate AWS Organizations accounts.

**Decision:** Use reusable Terraform modules under `infra/modules/` and isolated environment roots under `infra/envs/{dev,test,prod}`. Isolate state with keys `state/{env}/terraform.tfstate`. Isolate resources in a shared account with the naming prefix `photonics-{env}-*` and mandatory tags `Environment`, `Project`, and `ManagedBy`. Keep the same module and environment layout for a later multi-account promotion: add an `assume_role` ARN per environment in `providers.tf` so each root targets its Organizations account.

**Consequences:** Environment roots stay independently initializable. Single-account safety depends on naming, tags, and state keys. Multi-account promotion does not require a module rewrite.

## D-002 — `enable_live_compute` cost guardrail defaults to false in `dev` and `test`

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** Hourly AWS resources (ALB, ECS Fargate, NAT Gateway, SageMaker endpoints) can dominate practice-account spend. Serverless services can keep idle `dev` cost near $0.

**Decision:** Gate hourly compute behind `var.enable_live_compute`. Default the flag to `false` in both `dev` and `test`, and to `true` in `prod`. Live demos in `dev` or `test` must flip the flag on briefly and tear hourly resources back down.

**Consequences:** Accidental applies in `dev` or `test` do not create hourly compute. `prod` plans assume live compute is available. Coding agents must not change the `dev` or `test` default to `true`.

## D-003 — Default region `ca-central-1`

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** The platform needs one default region for providers, backends, and documentation.

**Decision:** Use `ca-central-1` as the default AWS region for every environment root, backend example, and Python environment helper.

**Consequences:** Examples, CI validation, and future resource modules share one region unless a later decision changes it.

## D-004 — Python + Terraform + SQL stack

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** The platform needs a small, inspectable stack for data generation, infrastructure, query, API, and ML pipeline work.

**Decision:** Implement application and test code in Python 3.11+, infrastructure in Terraform, and analytical access in SQL (Athena over Glue/S3). Lint Python with Ruff and test with pytest.

**Consequences:** Later PRs add FastAPI, Glue ETL, Athena SQL, and SageMaker Pipeline definitions on this stack rather than introducing a second application language or IaC tool.

## D-005 — S3 Raw/Curated/Quarantine layout and idempotent curated writes

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** Optical-test ingest needs a stable lake layout so generator runs, Glue ETL, and Athena partition projection all address the same objects. Replaying a raw file must not duplicate curated dies.

**Decision:** Write raw JSONL to `raw/optical_tests/ingest_date=YYYY-MM-DD/wafer_lot=LOT-XXX/run_<utc_ts>_<short_id>.jsonl`. Write curated Parquet to `curated/optical_tests/test_date=YYYY-MM-DD/wafer_lot=LOT-XXX/part-000.parquet`. Write rejected rows to `quarantine/optical_tests/ingest_date=YYYY-MM-DD/wafer_lot=LOT-XXX/`. Deduplicate curated rows on `(wafer_lot, wafer_id, die_x, die_y, measured_at)` and rewrite one Parquet object per partition so a replay converges.

**Consequences:** Athena can use partition projection on `test_date` and `wafer_lot`. Operators can re-run ETL for an ingest date without inflating yield counts. Quarantine stays inspectable beside the raw zone.

## D-006 — Row-level quarantine, >20% batch fail-fast, and additive schema evolution

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** A single corrupted sensor reading should not hold up an otherwise good wafer lot. A mostly corrupt file should not publish a silently truncated lot. Producers also need to add optional columns without breaking ingest.

**Decision:** Validate every row against the required core contract. Invalid rows receive an explicit `error_reason` (for example `missing_required_column: insertion_loss_db`) and go to quarantine. If more than 20% of rows in a batch fail, quarantine the entire batch and write nothing from that batch to Curated. Preserve additive optional columns on valid rows.

**Consequences:** Study `src/photonics_platform/etl/schema.py` and `src/photonics_platform/etl/quarantine.py` for the contract and routing rules. Curated yield stays available when a few dies are bad. File-level quarantine is reserved for batches that cross the 20% threshold.

## D-007 — On-demand ETL in `dev`/`test` with `enable_scheduled_etl` in `prod`

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** A scheduled Glue job that runs while nobody is testing creates idle spend. Production still needs a hands-off daily transform.

**Decision:** Gate the Glue scheduled trigger with `var.enable_scheduled_etl`. Default the flag to `false` in `dev` and `test`, and to `true` in `prod`. Operators start the job on demand in non-prod.

**Consequences:** Accidental applies in `dev` or `test` do not create a running schedule. `prod` plans include the daily trigger. Coding agents must not change the `dev` or `test` default to `true`.

## D-008 — Keyless GitHub Actions OIDC and native S3 state locking for manual deploys

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** Operators need a GitHub Web UI path to plan, apply, or destroy an environment without storing long-lived AWS access keys in the repository. Concurrent Terraform runs also need a lock that does not require a DynamoDB table. Default pull-request CI must stay credential-free.

**Decision:** Add `.github/workflows/deploy-infra.yml`, triggered only by `workflow_dispatch`. Authenticate with GitHub OIDC through `aws-actions/configure-aws-credentials` and the repository secret `AWS_DEPLOY_ROLE_ARN` in `ca-central-1`. Initialize remote state from the repository secret `TF_STATE_BUCKET` with key `state/{env}/terraform.tfstate`, `encrypt=true`, and native S3 locking (`use_lockfile=true`). Default the workflow action to `plan`. Keep `enable_live_compute` and `enable_scheduled_etl` on the environment `terraform.tfvars.example` defaults unless the operator overrides them. Run deploy jobs on Terraform 1.11 or later so `use_lockfile` is generally available.

**Consequences:** Pull-request CI remains free of AWS credentials. Manual deploys use short-lived OIDC credentials. State keys stay isolated per `D-001`, and locking uses the S3 lockfile instead of DynamoDB. Operators own `apply` and `destroy`; coding agents do not run those commands.

## D-009 — Glue Python Shell wheel packaging, built-in pyarrow, and a dedicated artifacts bucket

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** A live `ca-central-1` Glue Python Shell smoke test (`pythonshell`, Python 3.9) failed with `ModuleNotFoundError: No module named 'photonics_platform'`. Glue `--extra-py-files` installs `.whl` or `.egg` packages and does not add a downloaded `.zip` to `sys.path`. Installing `pyarrow==15.0.2` through `--additional-python-modules` also lengthened cold start and conflicted with the runtime's `awswrangler`. Storing Glue scripts in the raw bucket mixed trusted job artifacts with untrusted ingest data and tied artifact lifetime to raw-object expiration.

**Decision:** Package the ETL library as a reproducible, zero-dependency PEP 427 wheel (`photonics_platform-0.2.2-py3-none-any.whl`) built by `scripts/build_glue_wheel.py`. Point Glue `--extra-py-files` at that wheel. Rely on Glue Python Shell's built-in `pyarrow` (7.0.0 on Python 3.9) and keep Parquet IO on APIs available in `pyarrow >= 7.0.0`. Store the Glue script and wheel in `photonics-{env}-artifacts` with versioning, SSE-S3, public-access blocks, and a TLS-only bucket policy. Grant the Glue ETL role read-only access to that bucket. Keep raw, curated, and quarantine permissions scoped as before.

**Consequences:** Glue can import `photonics_platform` without a zip-path workaround or a pyarrow pip install. Artifact IAM and lifecycle stay separate from untrusted raw data. Terraform plan and apply rebuild the wheel through `data "external"` and the deploy workflow. The `.build/` output directory stays gitignored.

## D-010 — Allowlisted Athena query templates and dual API packaging

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** Callers need a programmatic path to wafer lots, yield, defect summaries, and a small set of Athena analyses. Accepting raw SQL would bypass partition-injection rules and open an injection path. Live `dev` should stay near $0, while v0.4.0 still needs a container image for ECS Fargate.

**Decision:** Expose a FastAPI query and access service with OpenAPI docs at `/docs`. Athena access goes through allowlisted named templates (`wafer_yield_by_lot`, `defect_summary`, `insertion_loss_outliers`) with strictly validated parameters. The API does not accept arbitrary raw SQL strings. Package the same service two ways: AWS Lambda (`python3.12`) behind HTTP API Gateway for the ~$0 serverless `dev` path, and a Docker image for ECS Fargate in v0.4.0. Store the Lambda deployment zip in `photonics-{env}-artifacts` (`D-009`), not in the raw bucket. Build the zip with `scripts/build_api_lambda.py` for Lambda Linux x86_64. Pull-request CI writes a stdlib stub zip so `terraform validate` stays credential-free and does not need pip network downloads.

**Consequences:** Query parameters stay inspectable and compatible with injected `wafer_lot` projection (`D-005`). Idle `dev` cost stays on Lambda and HTTP API Gateway. Operators deploy the zip through the existing GitHub Actions workflow after the Lambda build step. v0.4.0 can run the Docker image without rewriting the API.

## D-011 — Live ECS Fargate compute gated by `enable_live_compute`, with circuit-breaker deploys and dual scaling

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** v0.4.0 needs an auto-scaling, self-healing query path on ECS Fargate behind an ALB. Those resources bill hourly. A NAT Gateway would add about $32/month even during a short demo. Production still needs a documented hardening path that does not put tasks on public subnets.

**Decision:** Gate every compute, network, ALB, ECR, ECS, autoscaling, and alarm resource in `infra/modules/compute-service/` with `count = var.enable_live_compute ? 1 : 0` (`D-002`). Keep the flag `false` in `dev` and `test` so idle `dev` stays at $0.00/hr, and `true` in `prod`. When the flag is true, run two Fargate tasks (`desired_count = 2`) on a dedicated VPC across two `ca-central-1` AZs, with an internet-facing ALB, `/health` target checks, Container Insights, and CloudWatch alarms for unhealthy hosts and target 5XX. Use a deployment circuit breaker with rollback. Scale reactively on CPU (target 60) and ALB requests per target (target 500) between 1 and 6 tasks, and scale on a schedule in `America/Toronto`: `min_capacity = 2` Monday–Friday at 07:30, then `min_capacity = 1` Monday–Friday at 19:00. For short demos, place tasks in public subnets with `assign_public_ip = true` and allow inbound port 8000 only from the ALB security group, which avoids a NAT Gateway. Production hardening moves tasks to private subnets and reaches ECR, CloudWatch Logs, Athena, Glue, and S3 through a NAT Gateway or VPC endpoints.

**Consequences:** Accidental `dev` or `test` applies create zero hourly compute resources. Operators who flip `enable_live_compute` for a demo must push an image to `photonics-{env}-query-api` and tear the hourly stack down afterward. Self-healing is verified by stopping one ECS task and confirming the service restores desired count while `/health` stays available. Private-subnet networking is the production target and is not the default demo path.

## D-012 — API throttling, Lambda concurrency ceiling, and SSM `X-API-Key` auth

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** The public Query API is reachable through HTTP API Gateway on Lambda and, when live compute is enabled, through an internet-facing ALB on ECS Fargate. Unauthenticated callers could drive Athena scans, Lambda invocations, and Fargate scale-out. Paid controls such as AWS WAF, usage plans with API keys billed as extra products, or Secrets Manager would raise idle cost above the $0 target for `dev`.

**Decision:** Harden both public query paths at $0 extra AWS monthly cost (`D-012`). Set HTTP API Gateway `$default` stage `default_route_settings` to `throttling_rate_limit = 5` and `throttling_burst_limit = 10`. Default `lambda_reserved_concurrency` to `null` so `dev` and `test` omit `reserved_concurrent_executions` and rely on AWS's 10-execution regional Lambda quota plus API Gateway stage throttling (`5` req/s, burst `10`); `prod` sets `reserved_concurrent_executions = 5` on accounts with the standard 1,000+ quota. Generate a 32-character URL-safe key with the `random` provider and store it as an SSM Parameter Store `SecureString` at `/photonics/{env}/query-api/api-key` on the Standard tier. Export only the parameter name and ARN. Grant `ssm:GetParameter` on that exact ARN, plus `kms:Decrypt` constrained to SSM, to the Lambda execution role and the ECS task role. FastAPI requires `X-API-Key` on every `/v1/*` route, compares keys with `hmac.compare_digest`, and leaves `/health`, `/docs`, and `/openapi.json` unauthenticated. The process loads `PHOTONICS_API_KEY` for local runs and tests, otherwise fetches and caches the SSM value named by `API_KEY_SSM_PARAM`. Missing or wrong keys return HTTP 401. If neither source is configured, `/v1/*` fails closed unless `ALLOW_UNAUTHENTICATED_LOCAL=true`.

Operators retrieve the key after apply with:

```bash
aws ssm get-parameter \
  --name "$(terraform -chdir=infra/envs/dev output -json query_api | jq -r .api_key_ssm_parameter_name)" \
  --with-decryption \
  --query Parameter.Value \
  --output text
```

Call `/v1/*` with `-H "X-API-Key: $API_KEY"`. Do not write the plaintext key into Terraform outputs, git, or CI logs.

**Consequences:** Idle `dev` stays on Standard SSM parameters and API Gateway throttling, none of which add a monthly fee. `dev` and `test` bound stolen unauthenticated traffic with the stage throttle and the account's 10-execution regional Lambda quota; `prod` also caps the query function at 5 reserved concurrent executions. ECS tasks read the same SSM parameter when `enable_live_compute` is true. Pull-request CI remains credential-free because unit tests set `PHOTONICS_API_KEY` and mock SSM.

## D-013 — Dual-mode CV inference, drift monitor, and cost-safe SageMaker Pipelines

**Status:** Accepted  
**Date:** 2026-12-22

**Context:** v0.5.0 needs SageMaker Pipelines for tabular yield anomaly detection and CV wafer-die defect classification, plus a `/v1/cv/predict` path. SageMaker endpoints, training jobs, and always-on inference instances bill hourly. The Lambda zip must stay lightweight: torch, scikit-learn, and scipy cannot enter core runtime dependencies. Idle `dev` must remain at $0.00/hr, and `terraform apply` in `dev` must succeed without a pre-trained model artifact in S3.

**Decision:** Build pipeline definitions in `src/photonics_platform/ml/pipeline.py` for two workloads, each with Preprocess → Train → Evaluate → Conditional Model Registry. Register a model package in `photonics-{env}-defect-models` only when evaluation F1 (tabular) or accuracy (CV) meets the configured threshold. Run a pure-Python drift monitor (`drift.py`) that scores insertion-loss mean shift, z-score, defect-rate delta, and PSI, then returns `drift_detected` and `recommended_action` of `retrain` or `monitor`. Serve CV inference in two modes: `local` (default in `dev` and on Lambda) uses a deterministic linear classifier over die inspection features; `sagemaker` invokes `sagemaker-runtime` when `CV_INFERENCE_MODE=sagemaker` and `SAGEMAKER_ENDPOINT_NAME` is set. Retrain triggers (`retrain.py`) start a pipeline execution only when live compute is enabled and a pipeline name is configured; otherwise they return a dry-run plan. Expose `POST /v1/cv/predict`, `POST /v1/ml/drift-check`, and `POST /v1/ml/retrain` on the existing `v1` router so they inherit `X-API-Key` (`D-012`).

In Terraform, create the $0/mo SageMaker execution role `photonics-{env}-sagemaker-exec`, model package group, pipeline definitions, and EventBridge rules. Default `enable_scheduled_retrain` to `false` in `dev`/`test` and `true` in `prod`, matching `D-007`. Gate `aws_sagemaker_model`, endpoint configuration, and endpoint with `enable_live_compute` **and** a non-empty `sagemaker_model_image_uri`. Pass `CV_INFERENCE_MODE=local` when live compute is false and `sagemaker` when it is true. Count EventBridge `aws_lambda_permission` resources on the plan-time-known rule name; keep `source_arn` on the rule ARN, which is unknown until apply. Keep pipeline JSON on schema `2020-12-01`: `PropertyFiles` belongs on the Processing step object, Metadata values are strings, and the definition omits top-level keys that `CreatePipeline` does not accept.

**Consequences:** Idle `dev` creates no hourly ML resources. Local CV inference and drift checks add no SageMaker endpoint cost. Operators who want live SageMaker inference supply an image URI after a model exists. `/v1/*` stays authenticated. Pull-request CI remains credential-free because pipeline JSON, drift, local inference, and mocked SageMaker calls are unit-tested without AWS.
