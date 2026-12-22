"""FastAPI query and access service.

OpenAPI docs are served at ``/docs``. Named Athena templates only; raw SQL is
rejected (D-010). ``/v1`` routes require ``X-API-Key`` (D-012).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query

from photonics_platform import __version__
from photonics_platform.api.athena_client import AthenaQueryClient, AthenaQueryError
from photonics_platform.api.auth import require_api_key
from photonics_platform.api.schemas import (
    LOT_ID_PATTERN,
    AthenaQueryRequest,
    AthenaQueryResponse,
    CvPredictRequest,
    CvPredictResponse,
    DefectClassCount,
    DefectSummaryResponse,
    DriftCheckRequest,
    DriftCheckResponse,
    HealthResponse,
    RetrainRequest,
    RetrainResponse,
    WaferListResponse,
    YieldSummaryResponse,
)
from photonics_platform.api.settings import ApiSettings, load_settings
from photonics_platform.ml.cv_inference import CvInferenceError, predict_defect
from photonics_platform.ml.drift import check_drift
from photonics_platform.ml.retrain import trigger_retrain

LotId = Annotated[str, Path(pattern=LOT_ID_PATTERN, min_length=1, max_length=64)]
WaferLotQuery = Annotated[str, Query(pattern=LOT_ID_PATTERN, min_length=1, max_length=64)]


def get_settings() -> ApiSettings:
    return load_settings()


def get_query_client(
    settings: Annotated[ApiSettings, Depends(get_settings)],
) -> AthenaQueryClient:
    return AthenaQueryClient(settings)


def create_app() -> FastAPI:
    application = FastAPI(
        title="Photonics Query & Access API",
        version=__version__,
        description=(
            "Programmatic access to curated photonic wafer optical tests. "
            "Athena queries use allowlisted named templates (D-010). "
            "Send X-API-Key on /v1 routes (D-012). "
            "CV inference, drift checks, and retrain triggers follow D-013."
        ),
    )

    @application.get("/health", response_model=HealthResponse)
    def health(settings: Annotated[ApiSettings, Depends(get_settings)]) -> HealthResponse:
        return HealthResponse(
            status="ok",
            version=__version__,
            environment=settings.environment,
            athena_database=settings.athena_database,
            athena_workgroup=settings.athena_workgroup,
        )

    v1 = APIRouter(prefix="/v1", dependencies=[Depends(require_api_key)])

    @v1.get("/wafers", response_model=WaferListResponse)
    def list_wafers(
        client: Annotated[AthenaQueryClient, Depends(get_query_client)],
    ) -> WaferListResponse:
        return WaferListResponse(wafer_lots=client.list_wafer_lots())

    @v1.get("/wafers/{lot_id}/yield", response_model=YieldSummaryResponse)
    def wafer_yield(
        lot_id: LotId,
        client: Annotated[AthenaQueryClient, Depends(get_query_client)],
    ) -> YieldSummaryResponse:
        try:
            summary = client.wafer_yield(lot_id)
        except AthenaQueryError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if summary is None:
            raise HTTPException(status_code=404, detail=f"no curated rows for lot {lot_id}")
        return YieldSummaryResponse(**summary)

    @v1.get("/defects/summary", response_model=DefectSummaryResponse)
    def defects_summary(
        wafer_lot: WaferLotQuery,
        client: Annotated[AthenaQueryClient, Depends(get_query_client)],
    ) -> DefectSummaryResponse:
        try:
            rows = client.defect_summary(wafer_lot)
        except AthenaQueryError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return DefectSummaryResponse(
            wafer_lot=wafer_lot,
            defects=[
                DefectClassCount(
                    defect_class=row["defect_class"],
                    defect_count=row["defect_count"],
                )
                for row in rows
            ],
        )

    @v1.post("/queries/athena", response_model=AthenaQueryResponse)
    def run_athena_query(
        body: AthenaQueryRequest,
        client: Annotated[AthenaQueryClient, Depends(get_query_client)],
    ) -> AthenaQueryResponse:
        try:
            rows = client.run_named_query(
                body.query_name,
                wafer_lot=body.parameters.wafer_lot,
                min_insertion_loss_db=body.parameters.min_insertion_loss_db,
            )
        except AthenaQueryError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return AthenaQueryResponse(
            query_name=body.query_name,
            parameters=body.parameters,
            rows=rows,
        )

    @v1.post("/cv/predict", response_model=CvPredictResponse)
    def cv_predict(body: CvPredictRequest) -> CvPredictResponse:
        try:
            result = predict_defect(body.model_dump())
        except CvInferenceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return CvPredictResponse(**result)

    @v1.post("/ml/drift-check", response_model=DriftCheckResponse)
    def drift_check(body: DriftCheckRequest) -> DriftCheckResponse:
        try:
            report = check_drift(body.batch.model_dump(), body.baseline.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return DriftCheckResponse(**report.to_dict())

    @v1.post("/ml/retrain", response_model=RetrainResponse)
    def retrain(body: RetrainRequest) -> RetrainResponse:
        result = trigger_retrain(body.workload, body.reason, dry_run=body.dry_run)
        return RetrainResponse(**result.to_dict())

    application.include_router(v1)
    return application


app = create_app()
