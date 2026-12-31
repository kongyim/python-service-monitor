from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from service_monitor.models import ServiceStatus


class MonitoringEventType(StrEnum):
    INITIAL_FAILURE = "INITIAL_FAILURE"
    SERVICE_DOWN = "SERVICE_DOWN"
    SERVICE_RECOVERED = "SERVICE_RECOVERED"


@dataclass(frozen=True, slots=True)
class MonitoringEvent:
    event_type: MonitoringEventType
    service_id: int
    service_name: str
    service_url: str
    run_id: int
    previous_status: ServiceStatus | None
    current_status: ServiceStatus
    occurred_at: datetime
    status_code: int | None
    response_time: float
    error: str | None
    event_id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        expected_transition = {
            MonitoringEventType.INITIAL_FAILURE: (
                None,
                ServiceStatus.DOWN,
            ),
            MonitoringEventType.SERVICE_DOWN: (
                ServiceStatus.UP,
                ServiceStatus.DOWN,
            ),
            MonitoringEventType.SERVICE_RECOVERED: (
                ServiceStatus.DOWN,
                ServiceStatus.UP,
            ),
        }

        actual_transition = (
            self.previous_status,
            self.current_status,
        )

        if actual_transition != expected_transition[self.event_type]:
            raise ValueError(f"Invalid status transition for {self.event_type}")

        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Event timestamp must include a timezone")
