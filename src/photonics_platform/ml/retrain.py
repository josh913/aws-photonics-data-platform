"""Manual and event-driven SageMaker Pipeline retrain triggers (D-013).

Starts ``start_pipeline_execution`` when live compute is enabled and a
pipeline name is configured. Otherwise returns a dry-run plan so ``dev``
stays at $0.00/hr.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from photonics_platform.ml.pipeline import CV_WORKLOAD, TABULAR_WORKLOAD, pipeline_name

Workload = Literal["tabular", "cv"]


@dataclass(frozen=True)
class RetrainResult:
    status: str
    workload: str
    reason: str
    dry_run: bool
    pipeline_name: str
    execution_arn: str | None = None
    plan: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def live_compute_enabled() -> bool:
    return os.environ.get("ENABLE_LIVE_COMPUTE", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def configured_pipeline_name(workload: Workload) -> str:
    if workload == TABULAR_WORKLOAD:
        explicit = os.environ.get("SAGEMAKER_PIPELINE_NAME_TABULAR", "").strip()
    else:
        explicit = os.environ.get("SAGEMAKER_PIPELINE_NAME_CV", "").strip()
    shared = os.environ.get("SAGEMAKER_PIPELINE_NAME", "").strip()
    if explicit:
        return explicit
    if shared:
        return shared
    environment = os.environ.get("ENVIRONMENT", "dev")
    return pipeline_name(environment, workload)


def pipeline_name_is_configured(workload: Workload) -> bool:
    if workload == TABULAR_WORKLOAD:
        explicit = os.environ.get("SAGEMAKER_PIPELINE_NAME_TABULAR", "").strip()
    else:
        explicit = os.environ.get("SAGEMAKER_PIPELINE_NAME_CV", "").strip()
    shared = os.environ.get("SAGEMAKER_PIPELINE_NAME", "").strip()
    return bool(explicit or shared)


def trigger_retrain(
    workload: Workload,
    reason: str,
    *,
    dry_run: bool = True,
    source: str = "manual",
    sagemaker_client: Any | None = None,
) -> RetrainResult:
    """Start a pipeline execution or return a local dry-run plan."""
    if workload not in (TABULAR_WORKLOAD, CV_WORKLOAD):
        raise ValueError("workload must be 'tabular' or 'cv'")

    name = configured_pipeline_name(workload)
    live = live_compute_enabled()
    named = pipeline_name_is_configured(workload)
    should_dry_run = dry_run or (not live) or (not named)

    plan = {
        "action": "start_pipeline_execution",
        "pipeline_name": name,
        "workload": workload,
        "reason": reason,
        "source": source,
        "enable_live_compute": live,
        "pipeline_configured": named,
    }

    if should_dry_run:
        return RetrainResult(
            status="dry_run",
            workload=workload,
            reason=reason,
            dry_run=True,
            pipeline_name=name,
            execution_arn=None,
            plan=plan,
        )

    client = sagemaker_client
    if client is None:
        import boto3

        client = boto3.client("sagemaker")

    response = client.start_pipeline_execution(
        PipelineName=name,
        PipelineExecutionDisplayName=f"{workload}-retrain",
    )
    execution_arn = str(response.get("PipelineExecutionArn") or "")
    return RetrainResult(
        status="started",
        workload=workload,
        reason=reason,
        dry_run=False,
        pipeline_name=name,
        execution_arn=execution_arn or None,
        plan=plan,
    )


def handle_retrain_event(event: dict[str, Any]) -> dict[str, Any]:
    """Handle EventBridge schedule or S3 curated-object events."""
    source = str(event.get("source") or "aws.events")
    detail_type = str(event.get("detail-type") or "")
    reason = f"{source}:{detail_type}" if detail_type else source
    trigger_source = "s3" if source == "aws.s3" else "schedule"
    # Automated triggers default to the live path; dry-run still applies when
    # live compute is off or the pipeline name is unset (D-013).
    results = [
        trigger_retrain("tabular", reason, dry_run=False, source=trigger_source).to_dict(),
        trigger_retrain("cv", reason, dry_run=False, source=trigger_source).to_dict(),
    ]
    return {"status": "accepted", "source": trigger_source, "results": results}
