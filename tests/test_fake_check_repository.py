from datetime import UTC, datetime, timedelta

import pytest

from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
    ServiceStatus,
)
from tests.fakes.check_repository import FakeCheckRepository

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def make_result(
    service_id: int,
    status_code: int | None = 200,
) -> ServiceCheckResult:
    return ServiceCheckResult(
        service_id=service_id,
        result=CheckResult(
            name=f"Service {service_id}",
            url=f"https://service-{service_id}.example.com",
            status_code=status_code,
            response_time=100.0,
            error=None,
        ),
    )


async def add_run(
    repository: FakeCheckRepository,
    *,
    checked_at: datetime = BASE_TIME,
    results: list[ServiceCheckResult],
) -> None:
    await repository.create_run(
        started_at=checked_at - timedelta(seconds=1),
        completed_at=checked_at,
        results=results,
    )


async def test_latest_statuses_empty_input(
    fake_check_repository: FakeCheckRepository,
) -> None:
    await add_run(
        fake_check_repository,
        results=[make_result(1)],
    )

    statuses = await fake_check_repository.get_latest_statuses([])

    assert statuses == {}


async def test_latest_statuses_no_history(
    fake_check_repository: FakeCheckRepository,
) -> None:
    statuses = await fake_check_repository.get_latest_statuses([1, 2])

    assert statuses == {}


async def test_latest_statuses_multiple_services(
    fake_check_repository: FakeCheckRepository,
) -> None:
    await add_run(
        fake_check_repository,
        results=[
            make_result(1, 200),
            make_result(2, 503),
        ],
    )

    await add_run(
        fake_check_repository,
        checked_at=BASE_TIME + timedelta(minutes=1),
        results=[
            make_result(1, 503),
            make_result(2, 200),
        ],
    )

    statuses = await fake_check_repository.get_latest_statuses([1, 2])

    assert statuses == {
        1: ServiceStatus.DOWN,
        2: ServiceStatus.UP,
    }


async def test_latest_statuses_requested_ids(
    fake_check_repository: FakeCheckRepository,
) -> None:
    await add_run(
        fake_check_repository,
        results=[
            make_result(1, 200),
            make_result(2, 503),
        ],
    )

    statuses = await fake_check_repository.get_latest_statuses([1, 1, 999])

    assert statuses == {
        1: ServiceStatus.UP,
    }


async def test_latest_statuses_same_timestamp(
    fake_check_repository: FakeCheckRepository,
) -> None:
    await add_run(
        fake_check_repository,
        results=[make_result(1, 200)],
    )

    await add_run(
        fake_check_repository,
        results=[make_result(1, 503)],
    )

    statuses = await fake_check_repository.get_latest_statuses([1])

    assert statuses[1] is ServiceStatus.DOWN


async def test_latest_statuses_timestamp_priority(
    fake_check_repository: FakeCheckRepository,
) -> None:
    await add_run(
        fake_check_repository,
        checked_at=BASE_TIME + timedelta(minutes=5),
        results=[make_result(1, 200)],
    )

    await add_run(
        fake_check_repository,
        checked_at=BASE_TIME,
        results=[make_result(1, 503)],
    )

    statuses = await fake_check_repository.get_latest_statuses([1])

    assert statuses[1] is ServiceStatus.UP


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (199, ServiceStatus.DOWN),
        (200, ServiceStatus.UP),
        (299, ServiceStatus.UP),
        (300, ServiceStatus.DOWN),
        (None, ServiceStatus.DOWN),
    ],
)
async def test_latest_statuses_classification(
    fake_check_repository: FakeCheckRepository,
    status_code: int | None,
    expected: ServiceStatus,
) -> None:
    await add_run(
        fake_check_repository,
        results=[
            make_result(1, status_code),
        ],
    )

    statuses = await fake_check_repository.get_latest_statuses([1])

    assert statuses[1] is expected
