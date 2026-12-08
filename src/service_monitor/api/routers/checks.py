from time import perf_counter

from fastapi import APIRouter

from service_monitor.api.dependencies import (
    CheckerDep,
    ServiceRepositoryDep,
    SessionDep,
)
from service_monitor.api.schemas import (
    CheckRequest,
    CheckResponse,
    CheckResultResponse,
)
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
    session: SessionDep,
) -> CheckResponse:
    async with session.begin():
        stored_services = await repository.get_all(active_only=True)
    services = [service.to_config() for service in stored_services]

    start = perf_counter()

    results = await run_checks(
        checker,
        services,
        max_concurrency=request.max_concurrency,
    )

    elapsed = perf_counter() - start

    up = sum(1 for result in results if result.is_healthy)

    return CheckResponse(
        total=len(results),
        up=up,
        down=len(results) - up,
        execution_time=round(elapsed, 3),
        results=[CheckResultResponse.model_validate(result) for result in results],
    )
