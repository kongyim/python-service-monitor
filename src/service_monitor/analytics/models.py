from dataclasses import dataclass
from datetime import datetime

from service_monitor.models import ServiceStatus


@dataclass(frozen=True, slots=True)
class AnalyticsRecord:
    service_id: int
    service_name: str
    status_code: int | None
    response_time: float
    checked_at: datetime

    @property
    def is_healthy(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300

    @property
    def status(self) -> ServiceStatus:
        return ServiceStatus.UP if self.is_healthy else ServiceStatus.DOWN
