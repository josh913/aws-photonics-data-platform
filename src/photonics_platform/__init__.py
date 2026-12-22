"""AWS Photonics Data & ML Platform."""

from photonics_platform.config import (
    DEFAULT_REGION,
    ENVIRONMENTS,
    PROJECT_NAME,
    EnvironmentConfig,
    get_environment_config,
    live_compute_enabled,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_REGION",
    "ENVIRONMENTS",
    "PROJECT_NAME",
    "EnvironmentConfig",
    "__version__",
    "get_environment_config",
    "live_compute_enabled",
]
