from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from service_monitor.api.dependencies import (
    ServiceRepositoryDep,
    SessionDep,
)
from service_monitor.api.schemas import (
    ServiceCreate,
    ServiceResponse,
    ServiceUpdate,
)
from service_monitor.db.errors import (
    is_duplicate_service_name,
)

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
