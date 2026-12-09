from datetime import UTC, datetime
from time import perf_counter

from fastapi import APIRouter

from service_monitor.api.dependencies import (
    CheckerDep,
    CheckRespositoryDep,
    ServiceRepositoryDep,
    SessionDep,
)
from service_monitor.api.schemas import (
    CheckRequest,
    CheckResponse,
    CheckResultResponse,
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
    check_repository: CheckRespositoryDep,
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
