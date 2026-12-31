from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from service_monitor.events import (
    MonitoringEvent,
    MonitoringEventType,
)
from service_monitor.models import ServiceStatus

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def monitoring_event() -> MonitoringEvent:
    return MonitoringEvent(
        event_type=MonitoringEventType.SERVICE_DOWN,
        service_id=15,
        service_name="GitHub",
        service_url="https://github.com",
        run_id=105,
        previous_status=ServiceStatus.UP,
        current_status=ServiceStatus.DOWN,
        occurred_at=BASE_TIME,
        status_code=503,
        response_time=125.5,
        error=None,
    )


@pytest.mark.parametrize(
    ("event_type", "previous", "current"),
    [
        (
            MonitoringEventType.INITIAL_FAILURE,
            None,
            ServiceStatus.DOWN,
        ),
        (
            MonitoringEventType.SERVICE_DOWN,
            ServiceStatus.UP,
            ServiceStatus.DOWN,
        ),
        (
            MonitoringEventType.SERVICE_RECOVERED,
            ServiceStatus.DOWN,
            ServiceStatus.UP,
        ),
    ],
)
def test_valid_event_transitions(
    monitoring_event: MonitoringEvent,
    event_type: MonitoringEventType,
    previous: ServiceStatus | None,
    current: ServiceStatus,
) -> None:
    event = replace(
        monitoring_event,
        event_type=event_type,
        previous_status=previous,
        current_status=current,
        status_code=(200 if current is ServiceStatus.UP else 503),
    )

    assert event.event_type is event_type
    assert event.previous_status is previous
    assert event.current_status is current


@pytest.mark.parametrize(
    ("event_type", "previous", "current"),
    [
        (
            MonitoringEventType.INITIAL_FAILURE,
            ServiceStatus.UP,
            ServiceStatus.DOWN,
        ),
        (
            MonitoringEventType.SERVICE_DOWN,
            ServiceStatus.DOWN,
            ServiceStatus.DOWN,
        ),
        (
            MonitoringEventType.SERVICE_RECOVERED,
            ServiceStatus.UP,
            ServiceStatus.DOWN,
        ),
    ],
)
def test_invalid_event_transitions(
    monitoring_event: MonitoringEvent,
    event_type: MonitoringEventType,
    previous: ServiceStatus | None,
    current: ServiceStatus,
) -> None:
    with pytest.raises(
        ValueError,
        match="Invalid status transition",
    ):
        replace(
            monitoring_event,
            event_type=event_type,
            previous_status=previous,
            current_status=current,
        )


def test_event_rejects_naive_timestamp(
    monitoring_event: MonitoringEvent,
) -> None:
    with pytest.raises(
        ValueError,
        match="Event timestamp must include a timezone",
    ):
        replace(
            monitoring_event,
            occurred_at=BASE_TIME.replace(tzinfo=None),
        )


def test_event_accepts_non_utc_timezone(
    monitoring_event: MonitoringEvent,
) -> None:
    offset = timezone(timedelta(hours=8))
    timestamp = BASE_TIME.astimezone(offset)

    event = replace(
        monitoring_event,
        occurred_at=timestamp,
    )

    assert event.occurred_at.utcoffset() == timedelta(hours=8)
    assert event.occurred_at == BASE_TIME


def test_event_is_immutable(
    monitoring_event: MonitoringEvent,
) -> None:
    attribute = "run_id"

    with pytest.raises(FrozenInstanceError):
        setattr(monitoring_event, attribute, 999)


def test_event_default_uuid(
    monitoring_event: MonitoringEvent,
) -> None:
    assert monitoring_event.event_id.version == 4


def test_event_preserves_explicit_uuid(
    monitoring_event: MonitoringEvent,
) -> None:
    event_id = uuid4()

    event = replace(
        monitoring_event,
        event_id=event_id,
    )

    assert event.event_id == event_id


def test_replace_preserves_event_identity(
    monitoring_event: MonitoringEvent,
) -> None:
    copied_event = replace(monitoring_event)

    assert copied_event is not monitoring_event
    assert copied_event.event_id == monitoring_event.event_id
    assert copied_event == monitoring_event
