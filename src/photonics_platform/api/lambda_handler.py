"""AWS Lambda entrypoint for the FastAPI query service.

Mangum adapts API Gateway HTTP API v2 events to the ASGI app (D-010).
"""

from __future__ import annotations

from mangum import Mangum

from photonics_platform.api.app import app

handler = Mangum(app, lifespan="off")
