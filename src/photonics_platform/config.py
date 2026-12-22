"""Environment and platform configuration helpers."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_REGION = "ca-central-1"  # D-003
PROJECT_NAME = "photonics"
ENVIRONMENTS = ("dev", "test", "prod")

__all__ = [
    "DEFAULT_REGION",
    "ENVIRONMENTS",
    "PROJECT_NAME",
    "EnvironmentConfig",
    "get_environment_config",
    "live_compute_enabled",
    "scheduled_etl_enabled",
]


def live_compute_enabled(environment: str) -> bool:
    """Return whether hourly compute is enabled by default for an environment.

    D-002: live compute stays off in dev and test, and is on in prod.
    """
    _validate_environment(environment)
    return environment == "prod"


def scheduled_etl_enabled(environment: str) -> bool:
    """Return whether scheduled Glue ETL is enabled by default.

    D-007: scheduled ETL stays off in dev and test, and is on in prod.
    """
    _validate_environment(environment)
    return environment == "prod"


@dataclass(frozen=True)
class EnvironmentConfig:
    """Resolved defaults for one deployment environment."""

    environment: str
    aws_region: str
    enable_live_compute: bool
    name_prefix: str
    state_key: str


def get_environment_config(
    environment: str,
    *,
    aws_region: str = DEFAULT_REGION,
    enable_live_compute: bool | None = None,
) -> EnvironmentConfig:
    """Build environment defaults used by local tooling and tests."""
    _validate_environment(environment)
    live = (
        live_compute_enabled(environment)
        if enable_live_compute is None
        else enable_live_compute
    )
    return EnvironmentConfig(
        environment=environment,
        aws_region=aws_region,
        enable_live_compute=live,
        name_prefix=f"{PROJECT_NAME}-{environment}",
        state_key=f"state/{environment}/terraform.tfstate",
    )


def _validate_environment(environment: str) -> None:
    if environment not in ENVIRONMENTS:
        allowed = ", ".join(ENVIRONMENTS)
        raise ValueError(f"environment must be one of {allowed}, got {environment!r}")
