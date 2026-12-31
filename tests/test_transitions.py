from datetime import UTC, datetime

import pytest

from service_monitor.events import MonitoringEventType
from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
    ServiceStatus,
)
from service_monitor.transitions import (
    build_monitoring_events,
    detect_transition,
)

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def make_result(
    service_id: int,
    status_code: int | None = 200,
    response_time: float = 100.0,
    error: str | None = None,
) -> ServiceCheckResult:
    return ServiceCheckResult(
        service_id=service_id,
        result=CheckResult(
            name=f"Service {service_id}",
            url=f"https://service-{service_id}.example.com",
            status_code=status_code,
            response_time=response_time,
            error=error,
        ),
    )


@pytest.mark.parametrize(
    ("previous", "current", "expected"),
    [
        (None, ServiceStatus.UP, None),
        (
            None,
            ServiceStatus.DOWN,
            MonitoringEventType.INITIAL_FAILURE,
        ),
        (ServiceStatus.UP, ServiceStatus.UP, None),
        (
            ServiceStatus.UP,
            ServiceStatus.DOWN,
            MonitoringEventType.SERVICE_DOWN,
        ),
        (
            ServiceStatus.DOWN,
            ServiceStatus.UP,
            MonitoringEventType.SERVICE_RECOVERED,
        ),
        (ServiceStatus.DOWN, ServiceStatus.DOWN, None),
    ],
)
def test_detect_transition(
    previous: ServiceStatus | None,
    current: ServiceStatus,
    expected: MonitoringEventType | None,
) -> None:
    assert detect_transition(previous, current) is expected


def test_build_events_empty_results() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={},
        results=[],
    )

    assert events == []


def test_build_events_no_transitions() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={
            1: ServiceStatus.UP,
            2: ServiceStatus.DOWN,
        },
        results=[
            make_result(1, 200),
            make_result(2, 503),
            make_result(3, 200),
        ],
    )

    assert events == []


def test_build_events_mixed_transitions() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={
            1: ServiceStatus.UP,
            2: ServiceStatus.UP,
            3: ServiceStatus.DOWN,
            4: ServiceStatus.DOWN,
        },
        results=[
            make_result(1, 200),
            make_result(2, 503),
            make_result(3, 200),
            make_result(4, 503),
            make_result(5, None),
            make_result(6, 200),
        ],
    )

    assert len(events) == 3

    assert [event.service_id for event in events] == [
        2,
        3,
        5,
    ]

    assert [event.event_type for event in events] == [
        MonitoringEventType.SERVICE_DOWN,
        MonitoringEventType.SERVICE_RECOVERED,
        MonitoringEventType.INITIAL_FAILURE,
    ]


def test_build_events_field_mapping() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={
            15: ServiceStatus.UP,
        },
        results=[
            make_result(
                15,
                status_code=None,
                response_time=5000.0,
                error="Request timed out",
            ),
        ],
    )

    assert len(events) == 1

    event = events[0]

    assert event.event_type is MonitoringEventType.SERVICE_DOWN
    assert event.service_id == 15
    assert event.service_name == "Service 15"
    assert event.service_url == "https://service-15.example.com"
    assert event.run_id == 105
    assert event.previous_status is ServiceStatus.UP
    assert event.current_status is ServiceStatus.DOWN
    assert event.occurred_at == BASE_TIME
    assert event.status_code is None
    assert event.response_time == 5000.0
    assert event.error == "Request timed out"
    assert event.event_id.version == 4


def test_build_events_unique_ids() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={},
        results=[
            make_result(1, 503),
            make_result(2, 503),
        ],
    )

    assert len(events) == 2
    assert events[0].event_id != events[1].event_id


def test_build_events_does_not_modify_inputs() -> None:
    previous_statuses = {
        1: ServiceStatus.UP,
    }

    results = [
        make_result(1, 503),
        make_result(2, 200),
    ]

    original_statuses = previous_statuses.copy()
    original_results = results.copy()

    build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses=previous_statuses,
        results=results,
    )

    assert previous_statuses == original_statuses
    assert results == original_results


def test_build_events_ignores_unchecked_services() -> None:
    events = build_monitoring_events(
        run_id=105,
        occurred_at=BASE_TIME,
        previous_statuses={
            1: ServiceStatus.UP,
            2: ServiceStatus.DOWN,
        },
        results=[
            make_result(1, 200),
        ],
    )

    assert events == []
