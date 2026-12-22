"""AWS Photonics Data & ML Platform."""

from photonics_platform.config import (
    DEFAULT_REGION,
    ENVIRONMENTS,
    PROJECT_NAME,
    EnvironmentConfig,
    get_environment_config,
    live_compute_enabled,
    scheduled_etl_enabled,
)

__version__ = "0.2.1"

__all__ = [
    "DEFAULT_REGION",
    "ENVIRONMENTS",
    "PROJECT_NAME",
    "EnvironmentConfig",
    "__version__",
    "get_environment_config",
    "live_compute_enabled",
    "scheduled_etl_enabled",
]
