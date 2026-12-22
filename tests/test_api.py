"""Query API tests with mocked Athena and S3 backends."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from photonics_platform.api.app import create_app, get_query_client, get_settings
from photonics_platform.api.athena_client import AthenaQueryClient
from photonics_platform.api.auth import reset_api_key_cache
from photonics_platform.api.lambda_handler import handler
from photonics_platform.api.settings import ApiSettings

TEST_API_KEY = "test-api-key"
AUTH_HEADERS = {"X-API-Key": TEST_API_KEY}


class FakeQueryClient:
    def __init__(self) -> None:
        self.named_queries: list[tuple[str, str, float | None]] = []

    def list_wafer_lots(self) -> list[str]:
        return ["LOT-001", "LOT-002"]

    def wafer_yield(self, lot_id: str) -> dict[str, Any] | None:
        if lot_id != "LOT-001":
            return None
        return {
            "lot_id": lot_id,
            "die_count": 10,
            "pass_count": 8,
            "fail_count": 2,
            "yield_pct": 80.0,
        }

    def defect_summary(self, wafer_lot: str) -> list[dict[str, Any]]:
        return [
            {"wafer_lot": wafer_lot, "defect_class": "scratch", "defect_count": 2},
            {"wafer_lot": wafer_lot, "defect_class": "void", "defect_count": 1},
        ]

    def run_named_query(
        self,
        query_name: str,
        *,
        wafer_lot: str,
        min_insertion_loss_db: float | None = None,
    ) -> list[dict[str, Any]]:
        self.named_queries.append((query_name, wafer_lot, min_insertion_loss_db))
        if query_name == "wafer_yield_by_lot":
            return [
                {
                    "wafer_lot": wafer_lot,
                    "die_count": "10",
                    "pass_count": "8",
                    "fail_count": "2",
                    "yield_pct": "80.0",
                }
            ]
        if query_name == "defect_summary":
            return self.defect_summary(wafer_lot)
        return [
            {
                "wafer_lot": wafer_lot,
                "wafer_id": "W01",
                "die_x": "1",
                "die_y": "2",
                "insertion_loss_db": "3.4",
            }
        ]


@pytest.fixture(autouse=True)
def _configured_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHOTONICS_API_KEY", TEST_API_KEY)
    monkeypatch.delenv("API_KEY_SSM_PARAM", raising=False)
    monkeypatch.delenv("ALLOW_UNAUTHENTICATED_LOCAL", raising=False)
    reset_api_key_cache()


def _settings() -> ApiSettings:
    return ApiSettings(
        environment="dev",
        aws_region="ca-central-1",
        athena_database="photonics_dev_catalog",
        athena_workgroup="photonics-dev-athena",
        athena_output_location="s3://photonics-dev-athena-results/queries/",
        curated_bucket="photonics-dev-curated",
        cv_inference_mode="local",
        sagemaker_endpoint_name="",
        enable_live_compute=False,
    )


def _client(
    fake: FakeQueryClient | None = None,
    *,
    headers: dict[str, str] | None = None,
) -> tuple[TestClient, FakeQueryClient]:
    fake = fake or FakeQueryClient()
    application = create_app()
    application.dependency_overrides[get_settings] = _settings
    application.dependency_overrides[get_query_client] = lambda: fake
    default_headers = AUTH_HEADERS if headers is None else headers
    return TestClient(application, headers=default_headers), fake


def test_health_returns_version_and_athena_targets() -> None:
    client, _ = _client(headers={})
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.5.2"
    assert body["environment"] == "dev"
    assert body["athena_database"] == "photonics_dev_catalog"
    assert body["athena_workgroup"] == "photonics-dev-athena"


def test_docs_and_openapi_are_unauthenticated() -> None:
    client, _ = _client(headers={})
    docs = client.get("/docs")
    openapi = client.get("/openapi.json")
    assert docs.status_code == 200
    assert openapi.status_code == 200
    schema = openapi.json()
    assert "APIKeyHeader" in schema["components"]["securitySchemes"]
    assert schema["paths"]["/v1/wafers"]["get"]["security"] == [{"APIKeyHeader": []}]


def test_list_wafers_returns_discovered_lots() -> None:
    client, _ = _client()
    response = client.get("/v1/wafers")
    assert response.status_code == 200
    assert response.json() == {"wafer_lots": ["LOT-001", "LOT-002"]}


def test_missing_api_key_is_unauthorized() -> None:
    client, _ = _client(headers={})
    response = client.get("/v1/wafers")
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}


def test_wrong_api_key_is_unauthorized() -> None:
    client, _ = _client(headers={"X-API-Key": "wrong-key"})
    response = client.get("/v1/wafers")
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}


def test_valid_api_key_allows_v1_routes() -> None:
    client, _ = _client()
    response = client.get("/v1/wafers")
    assert response.status_code == 200
    assert response.json()["wafer_lots"] == ["LOT-001", "LOT-002"]


def test_unconfigured_auth_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PHOTONICS_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY_SSM_PARAM", raising=False)
    client, _ = _client(headers={})
    response = client.get("/v1/wafers")
    assert response.status_code == 503
    assert response.json() == {"detail": "API key is not configured"}


def test_ssm_parameter_fetch_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PHOTONICS_API_KEY", raising=False)
    monkeypatch.setenv("API_KEY_SSM_PARAM", "/photonics/dev/query-api/api-key")
    reset_api_key_cache()

    calls: list[dict[str, Any]] = []

    class FakeSsm:
        def get_parameter(self, **kwargs: Any) -> dict[str, Any]:
            calls.append(kwargs)
            return {"Parameter": {"Value": TEST_API_KEY}}

    monkeypatch.setattr(
        "photonics_platform.api.auth.boto3.client",
        lambda service: FakeSsm() if service == "ssm" else None,
    )

    client, _ = _client()
    first = client.get("/v1/wafers")
    second = client.get("/v1/wafers")
    assert first.status_code == 200
    assert second.status_code == 200
    assert calls == [
        {"Name": "/photonics/dev/query-api/api-key", "WithDecryption": True},
    ]


def test_wafer_yield_returns_typed_summary() -> None:
    client, _ = _client()
    response = client.get("/v1/wafers/LOT-001/yield")
    assert response.status_code == 200
    assert response.json() == {
        "lot_id": "LOT-001",
        "die_count": 10,
        "pass_count": 8,
        "fail_count": 2,
        "yield_pct": 80.0,
    }


def test_defect_summary_returns_class_breakdown() -> None:
    client, _ = _client()
    response = client.get("/v1/defects/summary", params={"wafer_lot": "LOT-001"})
    assert response.status_code == 200
    body = response.json()
    assert body["wafer_lot"] == "LOT-001"
    assert body["defects"][0]["defect_class"] == "scratch"
    assert body["defects"][0]["defect_count"] == 2


def test_named_athena_query_runs_allowlisted_template() -> None:
    client, fake = _client()
    response = client.post(
        "/v1/queries/athena",
        json={
            "query_name": "insertion_loss_outliers",
            "parameters": {"wafer_lot": "LOT-001", "min_insertion_loss_db": 2.5},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["query_name"] == "insertion_loss_outliers"
    assert body["rows"][0]["insertion_loss_db"] == "3.4"
    assert fake.named_queries == [("insertion_loss_outliers", "LOT-001", 2.5)]


def test_invalid_lot_id_is_rejected() -> None:
    client, _ = _client()
    yield_response = client.get("/v1/wafers/LOT-001';DROP TABLE optical_tests;--/yield")
    defect_response = client.get(
        "/v1/defects/summary",
        params={"wafer_lot": "LOT-001 OR 1=1"},
    )
    query_response = client.post(
        "/v1/queries/athena",
        json={
            "query_name": "wafer_yield_by_lot",
            "parameters": {"wafer_lot": "LOT-001' OR '1'='1"},
        },
    )
    assert yield_response.status_code == 422
    assert defect_response.status_code == 422
    assert query_response.status_code == 422


def test_raw_sql_payload_is_rejected() -> None:
    client, _ = _client()
    response = client.post(
        "/v1/queries/athena",
        json={
            "query_name": "wafer_yield_by_lot",
            "parameters": {"wafer_lot": "LOT-001"},
            "sql": "SELECT * FROM optical_tests",
        },
    )
    assert response.status_code == 422


def test_unknown_query_name_is_rejected() -> None:
    client, _ = _client()
    response = client.post(
        "/v1/queries/athena",
        json={
            "query_name": "drop_everything",
            "parameters": {"wafer_lot": "LOT-001"},
        },
    )
    assert response.status_code == 422


def test_mangum_handler_health_smoke() -> None:
    event = {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": "/health",
        "rawQueryString": "",
        "headers": {"accept": "application/json"},
        "requestContext": {
            "accountId": "anonymous",
            "apiId": "api-id",
            "domainName": "example.execute-api.ca-central-1.amazonaws.com",
            "domainPrefix": "example",
            "http": {
                "method": "GET",
                "path": "/health",
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": "pytest",
            },
            "requestId": "req-1",
            "routeKey": "$default",
            "stage": "$default",
            "time": "22/Dec/2026:00:00:00 +0000",
            "timeEpoch": 1766361600000,
        },
        "isBase64Encoded": False,
    }
    response = handler(event, None)
    assert response["statusCode"] == 200
    assert "0.5.2" in response["body"]


def test_athena_client_lists_lots_from_s3_prefixes() -> None:
    class FakePaginator:
        def paginate(self, **kwargs: Any) -> list[dict[str, Any]]:
            prefix = kwargs["Prefix"]
            if prefix == "curated/optical_tests/":
                return [
                    {
                        "CommonPrefixes": [
                            {"Prefix": "curated/optical_tests/test_date=2026-12-22/"}
                        ]
                    }
                ]
            return [
                {
                    "CommonPrefixes": [
                        {
                            "Prefix": (
                                "curated/optical_tests/test_date=2026-12-22/"
                                "wafer_lot=LOT-001/"
                            )
                        }
                    ]
                }
            ]

    class FakeS3:
        def get_paginator(self, name: str) -> FakePaginator:
            assert name == "list_objects_v2"
            return FakePaginator()

    client = AthenaQueryClient(_settings(), s3_client=FakeS3())
    assert client.list_wafer_lots() == ["LOT-001"]


CV_PAYLOAD = {
    "wafer_lot": "LOT-001",
    "die_x": 4,
    "die_y": 5,
    "insertion_loss_db": 1.1,
    "return_loss_db": 48.0,
    "contrast_score": 0.9,
    "edge_gradient": 0.08,
    "spot_density": 0.03,
}


def test_cv_predict_requires_api_key() -> None:
    client, _ = _client(headers={})
    response = client.post("/v1/cv/predict", json=CV_PAYLOAD)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}


def test_cv_predict_returns_local_classification(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CV_INFERENCE_MODE", "local")
    monkeypatch.delenv("SAGEMAKER_ENDPOINT_NAME", raising=False)
    client, _ = _client()
    response = client.post("/v1/cv/predict", json=CV_PAYLOAD)
    assert response.status_code == 200
    body = response.json()
    assert body["inference_mode"] == "local"
    assert body["defect_class"] in {"none", "scratch", "particle", "edge_chip", "misalignment"}
    assert "probabilities" in body
    assert body["model_version"]


def test_drift_check_requires_api_key() -> None:
    client, _ = _client(headers={})
    response = client.post(
        "/v1/ml/drift-check",
        json={
            "batch": {"insertion_loss_mean": 1.2, "defect_rate": 0.05},
            "baseline": {"insertion_loss_mean": 1.2, "defect_rate": 0.05},
        },
    )
    assert response.status_code == 401


def test_drift_check_returns_monitor_and_retrain_reports() -> None:
    client, _ = _client()
    stable = client.post(
        "/v1/ml/drift-check",
        json={
            "batch": {
                "insertion_loss_mean": 1.21,
                "insertion_loss_std": 0.15,
                "defect_rate": 0.05,
            },
            "baseline": {
                "insertion_loss_mean": 1.20,
                "insertion_loss_std": 0.15,
                "defect_rate": 0.05,
            },
        },
    )
    drifted = client.post(
        "/v1/ml/drift-check",
        json={
            "batch": {
                "insertion_loss_mean": 2.10,
                "insertion_loss_std": 0.30,
                "defect_rate": 0.22,
            },
            "baseline": {
                "insertion_loss_mean": 1.20,
                "insertion_loss_std": 0.10,
                "defect_rate": 0.04,
            },
        },
    )
    assert stable.status_code == 200
    assert stable.json()["drift_detected"] is False
    assert stable.json()["recommended_action"] == "monitor"
    assert drifted.status_code == 200
    assert drifted.json()["drift_detected"] is True
    assert drifted.json()["recommended_action"] == "retrain"


def test_retrain_requires_api_key() -> None:
    client, _ = _client(headers={})
    response = client.post(
        "/v1/ml/retrain",
        json={"workload": "cv", "reason": "manual", "dry_run": True},
    )
    assert response.status_code == 401


def test_retrain_returns_dry_run_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_LIVE_COMPUTE", "false")
    client, _ = _client()
    response = client.post(
        "/v1/ml/retrain",
        json={"workload": "tabular", "reason": "manual interview check"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "dry_run"
    assert body["dry_run"] is True
    assert body["workload"] == "tabular"
    assert body["execution_arn"] is None
    assert body["pipeline_name"]
