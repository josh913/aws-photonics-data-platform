"""Pydantic request and response models for the query API.

Lot identifiers are constrained to ``^[A-Za-z0-9_-]{1,64}$`` because Athena
partition projection on ``wafer_lot`` is injected (D-005, D-010).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LOT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

QueryName = Literal["wafer_yield_by_lot", "defect_summary", "insertion_loss_outliers"]
CvDefectClass = Literal["none", "scratch", "particle", "edge_chip", "misalignment"]
MlWorkload = Literal["tabular", "cv"]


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


class CvPredictRequest(BaseModel):
    """Die inspection features for wafer-die defect classification (D-013)."""

    model_config = ConfigDict(extra="forbid")

    wafer_lot: str = Field(pattern=LOT_ID_PATTERN)
    die_x: int = Field(ge=0)
    die_y: int = Field(ge=0)
    insertion_loss_db: float = Field(ge=0, le=40)
    return_loss_db: float = Field(ge=0, le=80)
    contrast_score: float = Field(ge=0, le=1)
    edge_gradient: float = Field(ge=0, le=1)
    spot_density: float = Field(ge=0, le=1)
    image_uri: str | None = None


class CvPredictResponse(BaseModel):
    defect_class: CvDefectClass
    confidence: float
    probabilities: dict[str, float]
    inference_mode: Literal["local", "sagemaker"]
    model_version: str
    wafer_lot: str | None = None
    die_x: int | None = None
    die_y: int | None = None


class DriftStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insertion_loss_mean: float
    insertion_loss_std: float | None = Field(default=None, gt=0)
    defect_rate: float = Field(ge=0, le=1)
    insertion_loss_histogram: list[float] | None = None


class DriftCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch: DriftStats
    baseline: DriftStats


class DriftMetricScore(BaseModel):
    name: str
    value: float
    baseline: float
    score: float
    threshold: float
    drifted: bool
    method: str


class DriftCheckResponse(BaseModel):
    drift_detected: bool
    recommended_action: Literal["retrain", "monitor"]
    metrics: dict[str, DriftMetricScore]
    summary: str


class RetrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workload: MlWorkload
    reason: str = Field(min_length=1, max_length=256)
    dry_run: bool = True


class RetrainResponse(BaseModel):
    status: str
    workload: MlWorkload
    reason: str
    dry_run: bool
    pipeline_name: str
    execution_arn: str | None = None
    plan: dict[str, Any]
