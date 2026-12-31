import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from service_monitor.api.dependencies import AnalyticsServiceDep
from service_monitor.api.schemas import (
    AnalyticsMetricsResponse,
    AnalyticsQuery,
    AnalyticsTrendResponse,
    AnalyticsTrendsQuery,
)

router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


@router.get(
    "/metrics",
    response_model=list[AnalyticsMetricsResponse],
)
async def get_metrics(
    query: Annotated[AnalyticsQuery, Query()],
    service: AnalyticsServiceDep,
) -> list[AnalyticsMetricsResponse]:
    df = await service.get_metrics(
        start_at=query.start_at,
        end_at=query.end_at,
        service_id=query.service_id,
    )

    return [
        AnalyticsMetricsResponse.model_validate(record)
        for record in df.to_dict(orient="records")
    ]


@router.get(
    "/trends",
    response_model=list[AnalyticsTrendResponse],
)
async def get_trends(
    query: Annotated[AnalyticsTrendsQuery, Query()],
    service: AnalyticsServiceDep,
) -> list[AnalyticsTrendResponse]:
    df = await service.get_trends(
        start_at=query.start_at,
        end_at=query.end_at,
        service_id=query.service_id,
        frequency=query.frequency,
    )

    return [
        AnalyticsTrendResponse.model_validate(record)
        for record in df.to_dict(orient="records")
    ]


class AnalyticsExportQuery(AnalyticsTrendsQuery):
    report: Literal["metrics", "daily", "hourly"] = "metrics"


@router.get(
    "/export",
    response_class=Response,
    responses={
        200: {
            "content": {
                "text/csv": {},
            },
            "description": "Analytics CSV report",
        },
    },
)
async def export_report(
    query: Annotated[AnalyticsExportQuery, Query()],
    service: AnalyticsServiceDep,
) -> Response:
    if query.report == "metrics":
        df = await service.get_metrics(
            start_at=query.start_at,
            end_at=query.end_at,
            service_id=query.service_id,
        )
        filename = "service_metrics.csv"
    else:
        df = await service.get_trends(
            start_at=query.start_at,
            end_at=query.end_at,
            service_id=query.service_id,
            frequency="D" if query.report == "daily" else "h",
        )
        filename = f"{query.report}_trends.csv"

    csv_content = await asyncio.to_thread(
        df.to_csv,
        index=False,
        float_format="%.2f",
    )

    return Response(
        content=csv_content.encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": (f'attachment; filename="{filename}"'),
        },
    )
