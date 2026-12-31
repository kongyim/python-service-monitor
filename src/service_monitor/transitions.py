from datetime import datetime

from service_monitor.events import (
    MonitoringEvent,
    MonitoringEventType,
)
from service_monitor.models import (
    ServiceCheckResult,
    ServiceStatus,
)


def detect_transition(
    previous_status: ServiceStatus | None,
    current_status: ServiceStatus,
) -> MonitoringEventType | None:
    if previous_status == current_status:
        return None

    if previous_status is None:
        if current_status == ServiceStatus.DOWN:
            return MonitoringEventType.INITIAL_FAILURE

        return None

    if current_status == ServiceStatus.DOWN:
        return MonitoringEventType.SERVICE_DOWN

    return MonitoringEventType.SERVICE_RECOVERED


def build_monitoring_events(
    *,
    run_id: int,
    occurred_at: datetime,
    previous_statuses: dict[int, ServiceStatus],
    results: list[ServiceCheckResult],
) -> list[MonitoringEvent]:
    events: list[MonitoringEvent] = []

    for item in results:
        result = item.result

        previous_status = previous_statuses.get(item.service_id)

        current_status = result.status

        event_type = detect_transition(
            previous_status,
            current_status,
        )

        if event_type is None:
            continue

        events.append(
            MonitoringEvent(
                event_type=event_type,
                service_id=item.service_id,
                service_name=result.name,
                service_url=result.url,
                run_id=run_id,
                previous_status=previous_status,
                current_status=current_status,
                occurred_at=occurred_at,
                status_code=result.status_code,
                response_time=result.response_time,
                error=result.error,
            )
        )

    return events
