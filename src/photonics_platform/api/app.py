"""FastAPI query and access service.

OpenAPI docs are served at ``/docs``. Named Athena templates only; raw SQL is
rejected (D-010).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query

from photonics_platform import __version__
from photonics_platform.api.athena_client import AthenaQueryClient, AthenaQueryError
from photonics_platform.api.schemas import (
    LOT_ID_PATTERN,
    AthenaQueryRequest,
    AthenaQueryResponse,
    DefectClassCount,
    DefectSummaryResponse,
    HealthResponse,
    WaferListResponse,
    YieldSummaryResponse,
)
from photonics_platform.api.settings import ApiSettings, load_settings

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
            "Athena queries use allowlisted named templates (D-010)."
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

    @application.get("/v1/wafers", response_model=WaferListResponse)
    def list_wafers(
        client: Annotated[AthenaQueryClient, Depends(get_query_client)],
    ) -> WaferListResponse:
        return WaferListResponse(wafer_lots=client.list_wafer_lots())

    @application.get("/v1/wafers/{lot_id}/yield", response_model=YieldSummaryResponse)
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

    @application.get("/v1/defects/summary", response_model=DefectSummaryResponse)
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

    @application.post("/v1/queries/athena", response_model=AthenaQueryResponse)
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

    return application


app = create_app()
