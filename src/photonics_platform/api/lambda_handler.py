"""AWS Lambda entrypoint for the FastAPI query service.

Mangum adapts API Gateway HTTP API v2 events to the ASGI app (D-010).
EventBridge schedule and S3 curated-object events invoke the retrain
trigger in dry-run or live mode (D-013).
"""

from __future__ import annotations

from typing import Any

from mangum import Mangum

from photonics_platform.api.app import app
from photonics_platform.ml.retrain import handle_retrain_event

_mangum = Mangum(app, lifespan="off")


def _is_eventbridge(event: dict[str, Any]) -> bool:
    source = str(event.get("source") or "")
    return bool(event.get("detail-type")) and source in {"aws.events", "aws.s3"}


def handler(event: dict[str, Any], context: Any) -> Any:
    if isinstance(event, dict) and _is_eventbridge(event):
        return handle_retrain_event(event)
    return _mangum(event, context)
