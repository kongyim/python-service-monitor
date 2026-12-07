from fastapi import APIRouter

from service_monitor.api.schemas import ServiceResponse
from service_monitor.config import get_services

router = APIRouter(
    prefix="/services",
    tags=["Services"],
)


@router.get("", response_model=list[ServiceResponse])
async def list_services() -> list[ServiceResponse]:
    return [ServiceResponse.model_validate(service) for service in get_services()]
