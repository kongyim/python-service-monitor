from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query

from service_monitor.api.dependencies import (
    MonitoringServiceDep,
)
from service_monitor.api.dependencies import (
    CheckerDep,
    CheckRepositoryDep,
    ServiceRepositoryDep,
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
from service_monitor.models import ServiceCheckResult
from service_monitor.runner import run_checks

router = APIRouter(
    prefix="/checks",
    tags=["Checks"],
)


@router.post(
    "",
    response_model=CheckResponse,
)
async def create_check(
    request: CheckRequest,
    checker: CheckerDep,
    repository: ServiceRepositoryDep,
    check_repository: CheckRepositoryDep,
    session: SessionDep,
) -> CheckResponse:
    async with session.begin():
        stored_services = await repository.get_all(active_only=True)
    services = [service.to_config() for service in stored_services]

    started_at = datetime.now(UTC)
    start = perf_counter()

    results = await run_checks(
        checker,
        services,
        max_concurrency=request.max_concurrency,
    )

    elapsed = perf_counter() - start
    completed_at = datetime.now(UTC)

    service_results = [
        ServiceCheckResult(
            service_id=service.id,
            result=result,
        )
        for service, result in zip(stored_services, results, strict=True)
    ]

    async with session.begin():
        run = await check_repository.create_run(
            started_at=started_at,
            completed_at=completed_at,
            results=service_results,
        )

    return CheckResponse(
        run_id=run.id,
        started_at=run.started_at,
        completed_at=run.completed_at,
        total=run.total,
        up=run.up,
        down=run.down,
        execution_time=round(elapsed, 3),
        results=[CheckResultResponse.model_validate(result) for result in results],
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


@router.post(
    "",
    response_model=CheckResponse,
)
async def check_services(
    request: CheckRequest,
    monitoring_service: MonitoringServiceDep,
) -> CheckResponse:
    execution = await monitoring_service.run(
        max_concurrency=request.max_concurrency,
    )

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
            CheckResultResponse.model_validate(result) for result in execution.results
        ],
    )
