"""Pydantic request and response models for the query API.

Lot identifiers are constrained to ``^[A-Za-z0-9_-]{1,64}$`` because Athena
partition projection on ``wafer_lot`` is injected (D-005, D-010).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LOT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

QueryName = Literal["wafer_yield_by_lot", "defect_summary", "insertion_loss_outliers"]


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    athena_database: str
    athena_workgroup: str


class WaferListResponse(BaseModel):
    wafer_lots: list[str]


class YieldSummaryResponse(BaseModel):
    lot_id: str
    die_count: int
    pass_count: int
    fail_count: int
    yield_pct: float


class DefectClassCount(BaseModel):
    defect_class: str
    defect_count: int


class DefectSummaryResponse(BaseModel):
    wafer_lot: str
    defects: list[DefectClassCount]


class AthenaQueryParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wafer_lot: str = Field(pattern=LOT_ID_PATTERN)
    min_insertion_loss_db: float | None = Field(default=None, gt=0)


class AthenaQueryRequest(BaseModel):
    """Named-query runner. Raw SQL strings are rejected (D-010)."""

    model_config = ConfigDict(extra="forbid")

    query_name: QueryName
    parameters: AthenaQueryParameters


class AthenaQueryResponse(BaseModel):
    query_name: QueryName
    parameters: AthenaQueryParameters
    rows: list[dict[str, Any]]
