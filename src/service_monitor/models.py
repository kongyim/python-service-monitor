from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from service_monitor.events import MonitoringEvent


class ServiceStatus(StrEnum):
    UP = "UP"
    DOWN = "DOWN"


@dataclass(frozen=True, slots=True)
class ServiceConfig:
    name: str
    url: str


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    url: str
    status_code: int | None
    response_time: float
    error: str | None

    @property
    def is_healthy(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300

    @property
    def status(self) -> ServiceStatus:
        return ServiceStatus.UP if self.is_healthy else ServiceStatus.DOWN


@dataclass(frozen=True, slots=True)
class Service:
    id: int
    name: str
    url: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    def to_config(self) -> ServiceConfig:
        return ServiceConfig(
            name=self.name,
            url=self.url,
        )


@dataclass(frozen=True, slots=True)
class ServiceCheckResult:
    service_id: int
    result: CheckResult


@dataclass(frozen=True, slots=True)
class CheckRun:
    id: int
    started_at: datetime
    completed_at: datetime
    total: int
    up: int
    down: int


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    total: int
    offset: int
    limit: int


@dataclass(frozen=True, slots=True)
class HistoricalCheckResult:
    id: int
    service_id: int
    service_name: str
    service_url: str
    status_code: int | None
    response_time: float
    error: str | None
    checked_at: datetime

    @property
    def is_healthy(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300

    @property
    def status(self) -> ServiceStatus:
        return ServiceStatus.UP if self.is_healthy else ServiceStatus.DOWN


@dataclass(frozen=True, slots=True)
class CheckRunDetail:
    run: CheckRun
    results: list[HistoricalCheckResult]


@dataclass(frozen=True, slots=True)
class CheckHistoryFilter:
    status: ServiceStatus | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None

    def __post_init__(self) -> None:
        for value in (self.start_at, self.end_at):
            if value is not None and (
                value.tzinfo is None or value.utcoffset() is None
            ):
                raise ValueError("Date filters must include a timezone")

        if (
            self.start_at is not None
            and self.end_at is not None
            and self.start_at >= self.end_at
        ):
            raise ValueError("start_at must be earlier than end_at")


@dataclass(frozen=True, slots=True)
class ServiceStats:
    service_id: int
    total_checks: int
    up: int
    down: int
    avg_response_time: float | None
    min_response_time: float | None
    max_response_time: float | None
    avg_healthy_response_time: float | None

    @property
    def success_rate(self) -> float | None:
        if self.total_checks == 0:
            return None

        return self.up / self.total_checks * 100


@dataclass(frozen=True, slots=True)
class MonitoringExecution:
    run: CheckRun
    results: list[CheckResult]
    execution_time: float
    events: list["MonitoringEvent"] = field(default_factory=lambda: [])
