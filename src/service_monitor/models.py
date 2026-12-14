from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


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
