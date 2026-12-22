# Agent engineering standards

This file is the contract for humans and coding agents working in `aws-photonics-data-platform`.

## Repository layout

```
.
├── AGENTS.md
├── README.md
├── pyproject.toml
├── docs/
│   ├── decisions.md
│   └── architecture/overview.md
├── infra/
│   ├── modules/{data-lake,query-api,compute-service,ml-pipeline}/
│   └── envs/{dev,test,prod}/
├── src/photonics_platform/
└── tests/
```

- Python package code lives under `src/photonics_platform/`.
- Tests live under `tests/`.
- Terraform modules live under `infra/modules/`. Environment roots live under `infra/envs/{dev,test,prod}/`.
- Architecture narrative and diagrams live in `docs/architecture/overview.md`. Decision records live in `docs/decisions.md`.

## Test and lint commands

Run these before considering a change complete:

```bash
terraform fmt -check -recursive infra

for env in dev test prod; do
  terraform -chdir="infra/envs/${env}" init -backend=false
  terraform -chdir="infra/envs/${env}" validate
done

ruff check .
pytest
```

CI runs the same checks on pull requests and pushes to `main`. CI must succeed with zero AWS credentials.

## Hard guardrails

- Never commit secrets, credentials, `.env` files, AWS account IDs, role ARNs that embed account IDs, `backend.hcl`, local `*.tfvars` overrides, or Terraform state files (`*.tfstate*`).
- Never run `terraform apply`, `terraform destroy`, or any other command that creates, updates, or deletes AWS resources from a coding agent.
- Never configure live AWS credentials in CI for this repository's default checks.
- Keep `enable_live_compute = false` in `dev` and `test`. Only `prod` defaults to `true` (`D-002`).
- Keep `enable_scheduled_etl = false` in `dev` and `test`. Only `prod` defaults to `true` (`D-007`).
- Keep `enable_scheduled_retrain = false` in `dev` and `test`. Only `prod` defaults to `true` (`D-013`).
- Keep the default AWS region `ca-central-1` unless a decision record changes it (`D-003`).
- Use the naming prefix `photonics-{env}-*` and the mandatory tags `Environment`, `Project`, and `ManagedBy`.

## Documentation duties

- Update `docs/architecture/overview.md` whenever a pipeline, storage, query path, or infrastructure layout change lands.
- Log key architecture decisions in `docs/decisions.md` with the next `D-` ID.
- In code comments, cite the decision ID (for example `# D-002`) rather than naming people directly.

## Change discipline

- Prefer small, reviewable changes that match the current PR roadmap version.
- Keep modules reusable and environment roots isolated. Do not share Terraform state across `dev`, `test`, and `prod`.
- Add or update tests for Python behavior you introduce.
- Do not invent AWS account IDs, bucket names that include account IDs, or placeholder secrets.
