"""Runtime settings for the query API, loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

from photonics_platform.config import DEFAULT_REGION


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ApiSettings:
    environment: str
    aws_region: str
    athena_database: str
    athena_workgroup: str
    athena_output_location: str
    curated_bucket: str
    cv_inference_mode: str
    sagemaker_endpoint_name: str
    enable_live_compute: bool


def load_settings() -> ApiSettings:
    environment = os.environ.get("ENVIRONMENT", "dev")
    name_prefix = f"photonics-{environment}"
    catalog = name_prefix.replace("-", "_") + "_catalog"
    results_bucket = f"{name_prefix}-athena-results"
    live = _truthy(os.environ.get("ENABLE_LIVE_COMPUTE"))
    default_mode = "sagemaker" if live else "local"
    return ApiSettings(
        environment=environment,
        aws_region=os.environ.get("AWS_REGION", DEFAULT_REGION),
        athena_database=os.environ.get("ATHENA_DATABASE", catalog),
        athena_workgroup=os.environ.get("ATHENA_WORKGROUP", f"{name_prefix}-athena"),
        athena_output_location=os.environ.get(
            "ATHENA_OUTPUT_LOCATION",
            f"s3://{results_bucket}/queries/",
        ),
        curated_bucket=os.environ.get("CURATED_BUCKET", f"{name_prefix}-curated"),
        cv_inference_mode=os.environ.get("CV_INFERENCE_MODE", default_mode),
        sagemaker_endpoint_name=os.environ.get("SAGEMAKER_ENDPOINT_NAME", ""),
        enable_live_compute=live,
    )
