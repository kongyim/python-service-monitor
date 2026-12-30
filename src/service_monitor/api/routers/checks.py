import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from service_monitor.api.dependencies import (
    CheckRepositoryDep,
    MonitoringCoordinatorDep,
    MonitoringServiceDep,
    SessionDep,
)
from service_monitor.api.schemas import (
    CheckRequest,
    CheckResponse,
    CheckResultResponse,
    CheckRunDetailResponse,
    CheckRunResponse,
    HistoricalCheckResultResponse,
    PageResponse,
)
from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
from service_monitor.logging_context import (
    generate_correlation_id,
    logging_context,
)

router = APIRouter(
    prefix="/checks",
    tags=["Checks"],
)

logger = logging.getLogger(__name__)


@router.post("", response_model=CheckResponse)
async def create_check(
    request: CheckRequest,
    monitoring_service: MonitoringServiceDep,
    coordinator: MonitoringCoordinatorDep,
) -> CheckResponse:
    with logging_context(
        correlation_id=generate_correlation_id(),
        trigger="manual",
    ):
        try:
            execution = await coordinator.run(
                monitoring_service,
                max_concurrency=request.max_concurrency,
            )

        except MonitoringBusyError as exc:
            logger.info(
                "Manual monitoring skipped: another monitoring run is in progress",
                extra={
                    "event": "monitoring.skipped",
                },
            )

            raise HTTPException(
                status_code=409,
                detail=str(exc),
            ) from exc

        except MonitoringShuttingDownError as exc:
            logger.info(
                "Manual monitoring skipped: monitoring is shutting down",
                extra={
                    "event": "monitoring.skipped",
                },
            )

            raise HTTPException(
                status_code=503,
                detail=str(exc),
            ) from exc

        except Exception:
            logger.exception(
                "Manual monitoring failed",
                extra={
                    "event": "monitoring.failed",
                },
            )
            raise

        run = execution.run

        return CheckResponse(
            run_id=run.id,
            started_at=run.started_at,
            completed_at=run.completed_at,
            total=run.total,
            up=run.up,
            down=run.down,
            execution_time=round(
                execution.execution_time,
                3,
            ),
            results=[
                CheckResultResponse.model_validate(result)
                for result in execution.results
            ],
        )


@router.get(
    "",
    response_model=PageResponse[CheckRunResponse],
)
async def list_check_runs(
    repository: CheckRepositoryDep,
    session: SessionDep,
    offset: Annotated[
        int,
        Query(ge=0),
    ] = 0,
    limit: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
) -> PageResponse[CheckRunResponse]:
    async with session.begin():
        page = await repository.get_runs(
            offset=offset,
            limit=limit,
        )
        return PageResponse[CheckRunResponse](
            items=[CheckRunResponse.model_validate(run) for run in page.items],
            total=page.total,
            offset=page.offset,
            limit=page.limit,
        )


@router.get(
    "/{run_id}",
    response_model=CheckRunDetailResponse,
)
async def get_check_run(
    run_id: Annotated[int, Path(ge=1)],
    repository: CheckRepositoryDep,
    session: SessionDep,
) -> CheckRunDetailResponse:
    async with session.begin():
        detail = await repository.get_run_by_id(run_id)

    if detail is None:
        raise HTTPException(
            status_code=404,
            detail="Check run not found",
        )

    summary = CheckRunResponse.model_validate(detail.run)

    return CheckRunDetailResponse(
        **summary.model_dump(),
        results=[
            HistoricalCheckResultResponse.model_validate(result)
            for result in detail.results
        ],
    )
