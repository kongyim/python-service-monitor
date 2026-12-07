from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from service_monitor.models import ServiceStatus


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    url: str


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_concurrency: Annotated[
        int,
        Field(ge=1, le=20),
    ] = 5


class CheckResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    url: str
    status: ServiceStatus
    status_code: int | None
    response_time: float
    error: str | None
    is_healthy: bool


class CheckResponse(BaseModel):
    total: int
    up: int
    down: int
    execution_time: float
    results: list[CheckResultResponse]
