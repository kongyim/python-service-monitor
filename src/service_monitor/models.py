from dataclasses import dataclass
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
