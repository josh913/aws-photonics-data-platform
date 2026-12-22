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
