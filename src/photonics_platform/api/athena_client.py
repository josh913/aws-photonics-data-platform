"""Athena and S3 access helpers for the query API.

Named SQL comes from allowlisted builders. Callers never pass raw SQL (D-010).
Wafer-lot discovery uses S3 ListObjectsV2 prefixes so listing stays a $0 scan.
"""

from __future__ import annotations

import time
from typing import Any

import boto3

from photonics_platform.api.settings import ApiSettings
from photonics_platform.athena.queries import (
    defect_summary_sql,
    insertion_loss_outliers_sql,
    wafer_yield_by_lot_sql,
)
from photonics_platform.lake_paths import CURATED_PREFIX

_TERMINAL_STATES = frozenset({"SUCCEEDED", "FAILED", "CANCELLED"})
_DEFAULT_OUTLIER_THRESHOLD_DB = 3.0


class AthenaQueryError(RuntimeError):
    """Raised when Athena cannot complete a named query."""


class AthenaQueryClient:
    """Run allowlisted Athena queries and list curated wafer-lot prefixes."""

    def __init__(
        self,
        settings: ApiSettings,
        *,
        athena_client: Any | None = None,
        s3_client: Any | None = None,
        poll_interval_seconds: float = 0.4,
        timeout_seconds: float = 25.0,
    ) -> None:
        self.settings = settings
        self._athena = athena_client
        self._s3 = s3_client
        self.poll_interval_seconds = poll_interval_seconds
        self.timeout_seconds = timeout_seconds

    @property
    def athena(self) -> Any:
        if self._athena is None:
            self._athena = boto3.client("athena", region_name=self.settings.aws_region)
        return self._athena

    @property
    def s3(self) -> Any:
        if self._s3 is None:
            self._s3 = boto3.client("s3", region_name=self.settings.aws_region)
        return self._s3

    def list_wafer_lots(self) -> list[str]:
        """Discover wafer lots from curated/optical_tests/ prefixes."""
        lots: set[str] = set()
        date_prefixes = self._common_prefixes(f"{CURATED_PREFIX}/")
        for date_prefix in date_prefixes:
            for lot_prefix in self._common_prefixes(date_prefix):
                token = lot_prefix.rstrip("/").rsplit("/", 1)[-1]
                if token.startswith("wafer_lot="):
                    lot_id = token.split("=", 1)[1]
                    if lot_id:
                        lots.add(lot_id)
        return sorted(lots)

    def wafer_yield(self, lot_id: str) -> dict[str, Any] | None:
        sql = wafer_yield_by_lot_sql(self.settings.athena_database, wafer_lot=lot_id)
        rows = self.run_sql(sql)
        if not rows:
            return None
        row = rows[0]
        return {
            "lot_id": lot_id,
            "die_count": _as_int(row.get("die_count")),
            "pass_count": _as_int(row.get("pass_count")),
            "fail_count": _as_int(row.get("fail_count")),
            "yield_pct": _as_float(row.get("yield_pct")),
        }

    def defect_summary(self, wafer_lot: str) -> list[dict[str, Any]]:
        sql = defect_summary_sql(self.settings.athena_database, wafer_lot=wafer_lot)
        rows = self.run_sql(sql)
        return [
            {
                "wafer_lot": row.get("wafer_lot") or wafer_lot,
                "defect_class": row.get("defect_class") or "",
                "defect_count": _as_int(row.get("defect_count")),
            }
            for row in rows
        ]

    def run_named_query(
        self,
        query_name: str,
        *,
        wafer_lot: str,
        min_insertion_loss_db: float | None = None,
    ) -> list[dict[str, Any]]:
        sql = self._named_sql(
            query_name,
            wafer_lot=wafer_lot,
            min_insertion_loss_db=min_insertion_loss_db,
        )
        return self.run_sql(sql)

    def run_sql(self, sql: str) -> list[dict[str, Any]]:
        execution_id = self._start(sql)
        self._wait(execution_id)
        return self._results(execution_id)

    def _named_sql(
        self,
        query_name: str,
        *,
        wafer_lot: str,
        min_insertion_loss_db: float | None,
    ) -> str:
        database = self.settings.athena_database
        if query_name == "wafer_yield_by_lot":
            return wafer_yield_by_lot_sql(database, wafer_lot=wafer_lot)
        if query_name == "defect_summary":
            return defect_summary_sql(database, wafer_lot=wafer_lot)
        if query_name == "insertion_loss_outliers":
            threshold = (
                _DEFAULT_OUTLIER_THRESHOLD_DB
                if min_insertion_loss_db is None
                else min_insertion_loss_db
            )
            return insertion_loss_outliers_sql(
                database,
                threshold_db=threshold,
                wafer_lot=wafer_lot,
            )
        raise ValueError(f"unsupported query_name: {query_name!r}")

    def _start(self, sql: str) -> str:
        response = self.athena.start_query_execution(
            QueryString=sql,
            QueryExecutionContext={"Database": self.settings.athena_database},
            WorkGroup=self.settings.athena_workgroup,
            ResultConfiguration={"OutputLocation": self.settings.athena_output_location},
        )
        return response["QueryExecutionId"]

    def _wait(self, execution_id: str) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            response = self.athena.get_query_execution(QueryExecutionId=execution_id)
            state = response["QueryExecution"]["Status"]["State"]
            if state in _TERMINAL_STATES:
                if state != "SUCCEEDED":
                    reason = response["QueryExecution"]["Status"].get(
                        "StateChangeReason", state
                    )
                    raise AthenaQueryError(f"Athena query {execution_id} {state}: {reason}")
                return
            if time.monotonic() >= deadline:
                raise AthenaQueryError(f"Athena query {execution_id} timed out")
            time.sleep(self.poll_interval_seconds)

    def _results(self, execution_id: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        next_token: str | None = None
        header: list[str] | None = None
        while True:
            kwargs: dict[str, Any] = {"QueryExecutionId": execution_id}
            if next_token:
                kwargs["NextToken"] = next_token
            response = self.athena.get_query_results(**kwargs)
            result_rows = response.get("ResultSet", {}).get("Rows", [])
            start_index = 0
            if header is None:
                if not result_rows:
                    return []
                header = [_cell(col) for col in result_rows[0].get("Data", [])]
                start_index = 1
            for raw in result_rows[start_index:]:
                values = [_cell(col) for col in raw.get("Data", [])]
                rows.append(dict(zip(header, values, strict=False)))
            next_token = response.get("NextToken")
            if not next_token:
                return rows

    def _common_prefixes(self, prefix: str) -> list[str]:
        prefixes: list[str] = []
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(
            Bucket=self.settings.curated_bucket,
            Prefix=prefix,
            Delimiter="/",
        ):
            for item in page.get("CommonPrefixes", []):
                prefixes.append(item["Prefix"])
        return prefixes


def _cell(column: dict[str, Any]) -> str:
    value = column.get("VarCharValue")
    return "" if value is None else str(value)


def _as_int(value: Any) -> int:
    if value is None or value == "":
        return 0
    return int(float(value))


def _as_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)
