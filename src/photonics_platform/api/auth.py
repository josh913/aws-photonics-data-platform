"""X-API-Key authentication for /v1 query routes (D-012)."""

from __future__ import annotations

import hmac
import os
from typing import Annotated

import boto3
from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader

API_KEY_HEADER_NAME = "X-API-Key"
INVALID_API_KEY_DETAIL = "Invalid or missing API key"

api_key_header = APIKeyHeader(name=API_KEY_HEADER_NAME, auto_error=False)

_ssm_key_cache: dict[str, str] = {}


def reset_api_key_cache() -> None:
    """Clear the in-memory SSM API key cache. Used by tests."""
    _ssm_key_cache.clear()


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _load_ssm_api_key(parameter_name: str) -> str:
    cached = _ssm_key_cache.get(parameter_name)
    if cached is not None:
        return cached

    client = boto3.client("ssm")
    response = client.get_parameter(Name=parameter_name, WithDecryption=True)
    value = str(response["Parameter"]["Value"])
    _ssm_key_cache[parameter_name] = value
    return value


def expected_api_key() -> str | None:
    """Return the configured API key, or None when auth is not configured."""
    env_key = os.environ.get("PHOTONICS_API_KEY")
    if env_key:
        return env_key

    parameter_name = os.environ.get("API_KEY_SSM_PARAM")
    if parameter_name:
        return _load_ssm_api_key(parameter_name)

    return None


def _keys_match(provided: str, expected: str) -> bool:
    provided_bytes = provided.encode("utf-8")
    expected_bytes = expected.encode("utf-8")
    if len(provided_bytes) != len(expected_bytes):
        hmac.compare_digest(expected_bytes, expected_bytes)
        return False
    return hmac.compare_digest(provided_bytes, expected_bytes)


def require_api_key(
    provided: Annotated[str | None, Depends(api_key_header)],
) -> None:
    """Reject /v1 requests that omit or mismatch X-API-Key (D-012)."""
    configured = bool(os.environ.get("PHOTONICS_API_KEY") or os.environ.get("API_KEY_SSM_PARAM"))
    if not configured and _truthy(os.environ.get("ALLOW_UNAUTHENTICATED_LOCAL")):
        return

    try:
        expected = expected_api_key()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API key is unavailable",
        ) from exc

    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API key is not configured",
        )

    if provided is None or not _keys_match(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_API_KEY_DETAIL,
        )
