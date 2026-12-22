"""Smoke tests for package metadata and environment config helpers."""

import pytest

from photonics_platform import __version__
from photonics_platform.config import (
    DEFAULT_REGION,
    ENVIRONMENTS,
    PROJECT_NAME,
    get_environment_config,
    live_compute_enabled,
    scheduled_etl_enabled,
)


def test_package_version() -> None:
    assert __version__ == "0.5.1"


def test_default_region_and_project() -> None:
    assert DEFAULT_REGION == "ca-central-1"
    assert PROJECT_NAME == "photonics"
    assert ENVIRONMENTS == ("dev", "test", "prod")


@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        ("dev", False),
        ("test", False),
        ("prod", True),
    ],
)
def test_live_compute_defaults(environment: str, expected: bool) -> None:
    assert live_compute_enabled(environment) is expected
    assert scheduled_etl_enabled(environment) is expected


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_environment_config_helpers(environment: str) -> None:
    config = get_environment_config(environment)

    assert config.environment == environment
    assert config.aws_region == "ca-central-1"
    assert config.name_prefix == f"photonics-{environment}"
    assert config.state_key == f"state/{environment}/terraform.tfstate"
    assert config.enable_live_compute is (environment == "prod")


def test_environment_config_override() -> None:
    config = get_environment_config(
        "dev",
        aws_region="ca-central-1",
        enable_live_compute=True,
    )

    assert config.enable_live_compute is True
    assert config.name_prefix == "photonics-dev"


def test_unknown_environment_is_rejected() -> None:
    with pytest.raises(ValueError, match="environment must be one of"):
        live_compute_enabled("staging")

    with pytest.raises(ValueError, match="environment must be one of"):
        get_environment_config("staging")
