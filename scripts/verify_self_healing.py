#!/usr/bin/env python3
"""Verify query API health and ECS self-healing behind the ALB (D-011).

Checks ``/health`` and ``/v1/wafers/LOT-001/yield``. With ``--kill-one-task``,
stops one running ECS task and polls ``DescribeServices`` plus ``/health``
until the service replaces the task and running count recovers.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

DEFAULT_LOT_ID = "LOT-001"
DEFAULT_TIMEOUT_SECONDS = 180
DEFAULT_INTERVAL_SECONDS = 5
DEFAULT_REGION = "ca-central-1"


class VerificationError(RuntimeError):
    """Raised when a health, yield, or recovery check fails."""


def normalize_base_url(alb_dns: str) -> str:
    host = alb_dns.strip()
    if host.startswith("http://") or host.startswith("https://"):
        return host.rstrip("/") + "/"
    return f"http://{host.rstrip('/')}/"


def fetch_json(
    url: str,
    timeout: float = 10,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    request = urllib.request.Request(url, method="GET", headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise VerificationError(f"{url} returned HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise VerificationError(f"{url} request failed: {exc.reason}") from exc

    if status != 200:
        raise VerificationError(f"{url} returned HTTP {status}")
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise VerificationError(f"{url} did not return JSON") from exc
    if not isinstance(payload, dict):
        raise VerificationError(f"{url} JSON payload must be an object")
    return payload


def check_health(
    base_url: str,
    fetcher: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fetcher = fetcher or fetch_json
    payload = fetcher(urljoin(base_url, "health"))
    if payload.get("status") != "ok":
        raise VerificationError(f"/health status is {payload.get('status')!r}, expected 'ok'")
    return payload


def check_yield(
    base_url: str,
    lot_id: str = DEFAULT_LOT_ID,
    fetcher: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fetcher = fetcher or fetch_json
    payload = fetcher(urljoin(base_url, f"v1/wafers/{lot_id}/yield"))
    if payload.get("lot_id") != lot_id:
        raise VerificationError(f"yield lot_id is {payload.get('lot_id')!r}, expected {lot_id!r}")
    return payload


def describe_service(ecs_client: Any, cluster: str, service: str) -> dict[str, Any]:
    response = ecs_client.describe_services(cluster=cluster, services=[service])
    services = response.get("services") or []
    if not services:
        failures = response.get("failures") or []
        raise VerificationError(f"ECS service {service} not found in {cluster}: {failures}")
    return services[0]


def list_running_tasks(ecs_client: Any, cluster: str, service: str) -> list[str]:
    task_arns: list[str] = []
    paginator = getattr(ecs_client, "get_paginator", None)
    if callable(paginator):
        pages = ecs_client.get_paginator("list_tasks").paginate(
            cluster=cluster,
            serviceName=service,
            desiredStatus="RUNNING",
        )
        for page in pages:
            task_arns.extend(page.get("taskArns") or [])
        return task_arns

    response = ecs_client.list_tasks(
        cluster=cluster,
        serviceName=service,
        desiredStatus="RUNNING",
    )
    return list(response.get("taskArns") or [])


def stop_one_task(ecs_client: Any, cluster: str, service: str) -> str:
    task_arns = list_running_tasks(ecs_client, cluster, service)
    if not task_arns:
        raise VerificationError(f"no running tasks for service {service} in {cluster}")
    task_arn = task_arns[0]
    ecs_client.stop_task(
        cluster=cluster,
        task=task_arn,
        reason="verify_self_healing: stop one task to prove ECS replacement",
    )
    return task_arn


def wait_for_recovery(
    ecs_client: Any,
    cluster: str,
    service: str,
    health_url: str,
    *,
    stopped_task_arn: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
    sleeper: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    fetcher: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fetcher = fetcher or fetch_json
    deadline = clock() + timeout_seconds
    last_status: dict[str, Any] = {}
    health_failures = 0

    while clock() <= deadline:
        service_state = describe_service(ecs_client, cluster, service)
        desired = int(service_state.get("desiredCount") or 0)
        running = int(service_state.get("runningCount") or 0)
        pending = int(service_state.get("pendingCount") or 0)
        last_status = {
            "desiredCount": desired,
            "runningCount": running,
            "pendingCount": pending,
        }

        health_ok = False
        try:
            payload = fetcher(health_url)
            health_ok = payload.get("status") == "ok"
        except VerificationError:
            health_failures += 1

        replacement_ready = True
        if stopped_task_arn:
            running_arns = list_running_tasks(ecs_client, cluster, service)
            replacement_ready = (
                stopped_task_arn not in running_arns and len(running_arns) >= desired
            )

        if running == desired and pending == 0 and desired > 0 and health_ok and replacement_ready:
            last_status["health"] = "ok"
            last_status["healthFailuresDuringRecovery"] = health_failures
            return last_status

        sleeper(interval_seconds)

    raise VerificationError(
        "timed out waiting for ECS to replace the stopped task; "
        f"last status={last_status}, health_failures={health_failures}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alb-dns", required=True, help="ALB DNS name or base URL")
    parser.add_argument(
        "--lot-id",
        default=DEFAULT_LOT_ID,
        help="Wafer lot used for the yield check",
    )
    parser.add_argument(
        "--kill-one-task",
        action="store_true",
        help="Stop one ECS task and wait for recovery",
    )
    parser.add_argument("--cluster", help="ECS cluster name (required with --kill-one-task)")
    parser.add_argument("--service", help="ECS service name (required with --kill-one-task)")
    parser.add_argument("--region", default=DEFAULT_REGION, help="AWS region for ECS API calls")
    parser.add_argument(
        "--api-key",
        default=os.environ.get("PHOTONICS_API_KEY"),
        help="X-API-Key for /v1 routes. Defaults to PHOTONICS_API_KEY. D-012",
    )
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL_SECONDS)
    return parser


def main(argv: list[str] | None = None, ecs_client: Any | None = None) -> int:
    args = build_parser().parse_args(argv)
    base_url = normalize_base_url(args.alb_dns)

    health = check_health(base_url)
    print(json.dumps({"check": "health", "result": health}, sort_keys=True))

    def yield_fetcher(url: str) -> dict[str, Any]:
        headers = {"X-API-Key": args.api_key} if args.api_key else None
        return fetch_json(url, headers=headers)

    yield_payload = check_yield(base_url, lot_id=args.lot_id, fetcher=yield_fetcher)
    print(json.dumps({"check": "yield", "result": yield_payload}, sort_keys=True))

    if not args.kill_one_task:
        return 0

    if not args.cluster or not args.service:
        raise VerificationError("--kill-one-task requires --cluster and --service")

    client = ecs_client
    if client is None:
        import boto3

        client = boto3.client("ecs", region_name=args.region)

    stopped = stop_one_task(client, args.cluster, args.service)
    print(json.dumps({"check": "stop_task", "taskArn": stopped}, sort_keys=True))
    recovered = wait_for_recovery(
        client,
        args.cluster,
        args.service,
        urljoin(base_url, "health"),
        stopped_task_arn=stopped,
        timeout_seconds=args.timeout,
        interval_seconds=args.interval,
    )
    print(json.dumps({"check": "self_healing", "result": recovered}, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerificationError as exc:
        print(f"verification failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
