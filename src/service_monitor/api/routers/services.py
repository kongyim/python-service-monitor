from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError

from service_monitor.api.dependencies import (
    CheckRepositoryDep,
    ServiceRepositoryDep,
    SessionDep,
)
from service_monitor.api.schemas import (
    CheckHistoryQuery,
    HistoricalCheckResultResponse,
    PageResponse,
    ServiceCreate,
    ServiceResponse,
    ServiceStatsQuery,
    ServiceStatsResponse,
    ServiceUpdate,
)
from service_monitor.db.errors import (
    is_duplicate_service_name,
)
from service_monitor.models import CheckHistoryFilter

router = APIRouter(
    prefix="/services",
    tags=["Services"],
)


@router.get(
    "",
    response_model=list[ServiceResponse],
)
async def list_services(
    repository: ServiceRepositoryDep, active_only: bool = True
) -> list[ServiceResponse]:
    services = await repository.get_all(
        active_only=active_only,
    )
    return [ServiceResponse.model_validate(service) for service in services]


@router.get(
    "/{service_id}",
    response_model=ServiceResponse,
)
async def get_service(
    service_id: int,
    repository: ServiceRepositoryDep,
) -> ServiceResponse:
    service = await repository.get_by_id(service_id)

    if service is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service not found",
        )
    return ServiceResponse.model_validate(service)


@router.post(
    "",
    response_model=ServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_service(
    request: ServiceCreate,
    repository: ServiceRepositoryDep,
    session: SessionDep,
) -> ServiceResponse:
    try:
        async with session.begin():
            service = await repository.create(
                name=request.name,
                url=str(request.url),
            )
    except IntegrityError as exc:
        if is_duplicate_service_name(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Service name already exists",
            ) from exc
        raise
    return ServiceResponse.model_validate(service)


@router.patch(
    "/{service_id}",
    response_model=ServiceResponse,
)
async def uupdate_service(
    service_id: int,
    request: ServiceUpdate,
    repository: ServiceRepositoryDep,
    session: SessionDep,
) -> ServiceResponse:
    try:
        async with session.begin():
            service = await repository.update(
                service_id,
                name=request.name,
                url=(str(request.url) if request.url is not None else None),
                is_active=request.is_active,
            )

            if service is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Service not found",
                )
    except IntegrityError as exc:
        if is_duplicate_service_name(exc):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Service name already exists",
            ) from exc
        raise

    return ServiceResponse.model_validate(service)


@router.delete(
    "/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_service(
    service_id: int,
    repository: ServiceRepositoryDep,
    session: SessionDep,
) -> None:
    async with session.begin():
        service = await repository.update(
            service_id,
            is_active=False,
        )

        if service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )


@router.post(
    "/{service_id}/reactivate",
    response_model=ServiceResponse,
)
async def reactivate_service(
    service_id: int,
    repository: ServiceRepositoryDep,
    session: SessionDep,
) -> ServiceResponse:
    async with session.begin():
        service = await repository.update(
            service_id,
            is_active=True,
        )

        if service is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Service not found",
            )

    return ServiceResponse.model_validate(service)


@router.get(
    "/{service_id}/checks",
    response_model=PageResponse[HistoricalCheckResultResponse],
)
async def get_service_check_history(
    service_id: Annotated[int, Path(ge=1)],
    query: Annotated[CheckHistoryQuery, Query()],
    repository: ServiceRepositoryDep,
    check_repository: CheckRepositoryDep,
    session: SessionDep,
) -> PageResponse[HistoricalCheckResultResponse]:
    filters = CheckHistoryFilter(
        status=query.status,
        start_at=query.start_at,
        end_at=query.end_at,
    )

    async with session.begin():
        service = await repository.get_by_id(service_id)

        if service is None:
            raise HTTPException(
                status_code=404,
                detail="Service not found",
            )

        page = await check_repository.get_service_checks(
            service_id,
            filters=filters,
            offset=query.offset,
            limit=query.limit,
        )

    return PageResponse[HistoricalCheckResultResponse](
        items=[
            HistoricalCheckResultResponse.model_validate(result)
            for result in page.items
        ],
        total=page.total,
        offset=page.offset,
        limit=page.limit,
    )


@router.get(
    "/{service_id}/stats",
    response_model=ServiceStatsResponse,
)
async def get_service_stats(
    service_id: Annotated[int, Path(ge=1)],
    query: Annotated[ServiceStatsQuery, Query()],
    repository: ServiceRepositoryDep,
    check_repository: CheckRepositoryDep,
    session: SessionDep,
) -> ServiceStatsResponse:
    async with session.begin():
        service = await repository.get_by_id(service_id)

        if service is None:
            raise HTTPException(
                status_code=404,
                detail="Service not found",
            )

        stats = await check_repository.get_service_stats(
            service_id,
            start_at=query.start_at,
            end_at=query.end_at,
        )

    return ServiceStatsResponse.model_validate(stats)
