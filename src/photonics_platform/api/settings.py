"""Runtime settings for the query API, loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

from photonics_platform.config import DEFAULT_REGION


@dataclass(frozen=True)
class ApiSettings:
    environment: str
    aws_region: str
    athena_database: str
    athena_workgroup: str
    athena_output_location: str
    curated_bucket: str


def load_settings() -> ApiSettings:
    environment = os.environ.get("ENVIRONMENT", "dev")
    name_prefix = f"photonics-{environment}"
    catalog = name_prefix.replace("-", "_") + "_catalog"
    results_bucket = f"{name_prefix}-athena-results"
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
    )
