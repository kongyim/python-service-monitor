from datetime import datetime, timedelta
from typing import Annotated

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)

from service_monitor.analytics.trends import AggregationFrequency
from service_monitor.models import ServiceStatus

ServiceName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ServiceName
    url: HttpUrl


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ServiceName | None = None
    url: HttpUrl | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_update(self) -> "ServiceUpdate":
        if not self.model_fields_set:
            raise ValueError(
                "At least one field must be provided",
            )
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(
                    f"{field} cannot be null",
                )
        return self


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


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
    run_id: int
    started_at: datetime
    completed_at: datetime
    total: int
    up: int
    down: int
    execution_time: float
    results: list[CheckResultResponse]


class CheckRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    completed_at: datetime
    total: int
    up: int
    down: int


class PageResponse[T](BaseModel):
    items: list[T]
    total: int
    offset: int
    limit: int


class HistoricalCheckResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    service_name: str
    service_url: str
    status: ServiceStatus
    status_code: int | None
    response_time: float
    error: str | None
    checked_at: datetime
    is_healthy: bool


class CheckRunDetailResponse(CheckRunResponse):
    results: list[HistoricalCheckResultResponse]


class CheckHistoryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offset: Annotated[
        int,
        Field(ge=0),
    ] = 0

    limit: Annotated[
        int,
        Field(ge=1, le=100),
    ] = 20

    status: ServiceStatus | None = None

    start_at: AwareDatetime | None = None

    end_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "CheckHistoryQuery":
        if (
            self.start_at is not None
            and self.end_at is not None
            and self.start_at >= self.end_at
        ):
            raise ValueError("start_at must be earlier than end_at")

        return self


class ServiceStatsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_at: AwareDatetime | None = None
    end_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> "ServiceStatsQuery":
        if (
            self.start_at is not None
            and self.end_at is not None
            and self.start_at >= self.end_at
        ):
            raise ValueError("start_at must be earlier than end_at")

        return self


class ServiceStatsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: int
    total_checks: int
    up: int
    down: int
    success_rate: float | None
    avg_response_time: float | None
    min_response_time: float | None
    max_response_time: float | None
    avg_healthy_response_time: float | None


class AnalyticsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_at: AwareDatetime
    end_at: AwareDatetime
    service_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_date_range(self) -> "AnalyticsQuery":
        if self.start_at >= self.end_at:
            raise ValueError("start_at must be earlier than end_at")

        if self.end_at - self.start_at > timedelta(days=90):
            raise ValueError("Analytics date range cannot exceed 90 days")

        return self


class AnalyticsTrendsQuery(AnalyticsQuery):
    frequency: AggregationFrequency = "D"


class AnalyticsMetricsResponse(BaseModel):
    service_id: int
    service_name: str
    total_checks: int
    up: int
    down: int
    availability: float
    avg_response_time: float
    min_response_time: float
    max_response_time: float
    p50_response_time: float
    p95_response_time: float
    p99_response_time: float


class AnalyticsTrendResponse(BaseModel):
    service_id: int
    service_name: str
    checked_at: AwareDatetime
    total_checks: int
    up: int
    down: int
    availability: float
    avg_response_time: float
    max_response_time: float
    p95_response_time: float
