"""Unit tests for the ECS self-healing verification script."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "verify_self_healing.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("verify_self_healing", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = _load_script()


class FakeEcs:
    def __init__(
        self,
        *,
        desired: int = 2,
        running_arns: list[str] | None = None,
        recover_after_polls: int = 1,
    ) -> None:
        self.desired = desired
        self.running_arns = running_arns or [
            "arn:aws:ecs:task/aaa",
            "arn:aws:ecs:task/bbb",
        ]
        self.pending = 0
        self.stopped: list[str] = []
        self.polls = 0
        self.recover_after_polls = recover_after_polls
        self.replacement_arn = "arn:aws:ecs:task/ccc"

    def describe_services(self, cluster: str, services: list[str]) -> dict[str, Any]:
        self.polls += 1
        if self.stopped and self.polls > self.recover_after_polls:
            if self.replacement_arn not in self.running_arns:
                self.running_arns.append(self.replacement_arn)
            self.pending = 0
        running = len(self.running_arns)
        pending = 0 if running >= self.desired else 1
        return {
            "services": [
                {
                    "serviceName": services[0],
                    "desiredCount": self.desired,
                    "runningCount": running,
                    "pendingCount": pending,
                    "clusterArn": cluster,
                }
            ],
            "failures": [],
        }

    def list_tasks(self, cluster: str, serviceName: str, desiredStatus: str) -> dict[str, Any]:
        return {"taskArns": list(self.running_arns)}

    def stop_task(self, cluster: str, task: str, reason: str) -> dict[str, Any]:
        self.stopped.append(task)
        self.running_arns = [arn for arn in self.running_arns if arn != task]
        self.pending = 1
        self.polls = 0
        return {"task": {"taskArn": task, "reason": reason, "cluster": cluster}}


def test_normalize_base_url_adds_http() -> None:
    assert verify.normalize_base_url("alb.example.local") == "http://alb.example.local/"
    assert verify.normalize_base_url("http://alb.example.local/") == "http://alb.example.local/"


def test_check_health_and_yield_accept_ok_payloads() -> None:
    def fetcher(url: str) -> dict[str, Any]:
        if url.endswith("/health"):
            return {"status": "ok", "version": "0.4.2"}
        return {"lot_id": "LOT-001", "yield_pct": 80.0}

    health = verify.check_health("http://alb.example.local/", fetcher=fetcher)
    yielded = verify.check_yield("http://alb.example.local/", fetcher=fetcher)
    assert health["status"] == "ok"
    assert yielded["lot_id"] == "LOT-001"


def test_check_health_rejects_unhealthy_status() -> None:
    def fetcher(url: str) -> dict[str, Any]:
        return {"status": "degraded"}

    with pytest.raises(verify.VerificationError, match="expected 'ok'"):
        verify.check_health("http://alb.example.local/", fetcher=fetcher)


def test_stop_one_task_stops_the_first_running_task() -> None:
    ecs = FakeEcs()
    stopped = verify.stop_one_task(ecs, "photonics-dev-cluster", "photonics-dev-query-api")
    assert stopped == "arn:aws:ecs:task/aaa"
    assert ecs.running_arns == ["arn:aws:ecs:task/bbb"]


def test_wait_for_recovery_succeeds_when_ecs_replaces_task() -> None:
    ecs = FakeEcs(recover_after_polls=1)
    stopped = verify.stop_one_task(ecs, "cluster", "service")
    sleeps: list[float] = []

    def fetcher(url: str) -> dict[str, Any]:
        return {"status": "ok"}

    result = verify.wait_for_recovery(
        ecs,
        "cluster",
        "service",
        "http://alb.example.local/health",
        stopped_task_arn=stopped,
        timeout_seconds=30,
        interval_seconds=0,
        sleeper=sleeps.append,
        fetcher=fetcher,
    )
    assert result["runningCount"] == 2
    assert result["desiredCount"] == 2
    assert result["health"] == "ok"
    assert ecs.replacement_arn in ecs.running_arns
    assert stopped not in ecs.running_arns


def test_wait_for_recovery_times_out_when_task_is_not_replaced() -> None:
    ecs = FakeEcs(recover_after_polls=100)
    stopped = verify.stop_one_task(ecs, "cluster", "service")
    ticks = {"now": 0.0}

    def clock() -> float:
        return ticks["now"]

    def sleeper(seconds: float) -> None:
        ticks["now"] += 10

    def fetcher(url: str) -> dict[str, Any]:
        return {"status": "ok"}

    with pytest.raises(verify.VerificationError, match="timed out"):
        verify.wait_for_recovery(
            ecs,
            "cluster",
            "service",
            "http://alb.example.local/health",
            stopped_task_arn=stopped,
            timeout_seconds=15,
            interval_seconds=5,
            sleeper=sleeper,
            clock=clock,
            fetcher=fetcher,
        )


def test_main_requires_cluster_and_service_for_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    def fetcher(url: str, **_kwargs: Any) -> dict[str, Any]:
        if url.endswith("/health"):
            return {"status": "ok"}
        return {"lot_id": "LOT-001"}

    monkeypatch.setattr(verify, "fetch_json", fetcher)
    with pytest.raises(verify.VerificationError, match="--cluster and --service"):
        verify.main(["--alb-dns", "alb.example.local", "--kill-one-task"])


def test_main_kill_one_task_polls_until_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    ecs = FakeEcs(recover_after_polls=0)

    def fetcher(url: str, **_kwargs: Any) -> dict[str, Any]:
        if url.endswith("/health"):
            return {"status": "ok"}
        return {"lot_id": "LOT-001", "yield_pct": 91.0}

    monkeypatch.setattr(verify, "fetch_json", fetcher)
    monkeypatch.setattr(verify.time, "sleep", lambda _seconds: None)

    exit_code = verify.main(
        [
            "--alb-dns",
            "alb.example.local",
            "--kill-one-task",
            "--cluster",
            "photonics-dev-cluster",
            "--service",
            "photonics-dev-query-api",
            "--timeout",
            "5",
            "--interval",
            "0",
        ],
        ecs_client=ecs,
    )
    assert exit_code == 0
    assert ecs.stopped == ["arn:aws:ecs:task/aaa"]
    assert ecs.replacement_arn in ecs.running_arns
