from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
    ServiceORM,
)
from service_monitor.repositories.analytics import (
    SqlAlchemyAnalyticsRepository,
)

pytestmark = pytest.mark.integration

BASE_TIME = datetime(2026, 12, 31, 10, tzinfo=UTC)


async def create_service(
    session: AsyncSession,
    *,
    name: str,
    is_active: bool = True,
) -> ServiceORM:
    service = ServiceORM(
        name=name,
        url="https://example.com",
        is_active=is_active,
    )

    session.add(service)
    await session.flush()

    return service


async def create_check(
    session: AsyncSession,
    *,
    service_id: int,
    checked_at: datetime,
    status_code: int | None = 200,
    response_time: float = 100.0,
) -> CheckResultORM:
    is_healthy = status_code is not None and 200 <= status_code < 300

    run = CheckRunORM(
        started_at=checked_at - timedelta(seconds=1),
        completed_at=checked_at,
        total=1,
        up=int(is_healthy),
        down=int(not is_healthy),
    )

    session.add(run)
    await session.flush()

    result = CheckResultORM(
        service_id=service_id,
        check_run_id=run.id,
        status_code=status_code,
        response_time=response_time,
        error=None,
        checked_at=checked_at,
    )

    session.add(result)
    await session.flush()

    return result


async def test_get_analytics_records(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Google",
    )

    await create_check(
        db_session,
        service_id=service.id,
        checked_at=BASE_TIME,
        status_code=200,
        response_time=125.0,
    )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME - timedelta(hours=1),
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert len(records) == 1

    record = records[0]

    assert record.service_id == service.id
    assert record.service_name == "Analytics Google"
    assert record.status_code == 200
    assert record.response_time == pytest.approx(125.0)
    assert record.checked_at == BASE_TIME
    assert record.is_healthy


async def test_analytics_date_range_boundaries(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Date Range",
    )

    start_at = BASE_TIME
    end_at = BASE_TIME + timedelta(hours=1)

    for checked_at in [
        start_at - timedelta(seconds=1),
        start_at,
        start_at + timedelta(minutes=30),
        end_at,
        end_at + timedelta(seconds=1),
    ]:
        await create_check(
            db_session,
            service_id=service.id,
            checked_at=checked_at,
        )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=start_at,
        end_at=end_at,
    )

    assert len(records) == 2

    assert [record.checked_at for record in records] == [
        start_at,
        start_at + timedelta(minutes=30),
    ]


async def test_analytics_service_filter(
    db_session: AsyncSession,
) -> None:
    google = await create_service(
        db_session,
        name="Analytics Google",
    )

    github = await create_service(
        db_session,
        name="Analytics GitHub",
    )

    for service in [google, github]:
        await create_check(
            db_session,
            service_id=service.id,
            checked_at=BASE_TIME,
        )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
        service_id=github.id,
    )

    assert len(records) == 1
    assert records[0].service_id == github.id
    assert records[0].service_name == "Analytics GitHub"


async def test_analytics_includes_inactive_services(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Inactive",
        is_active=False,
    )

    await create_check(
        db_session,
        service_id=service.id,
        checked_at=BASE_TIME,
    )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert len(records) == 1
    assert records[0].service_id == service.id


async def test_analytics_missing_status_code(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Timeout",
    )

    await create_check(
        db_session,
        service_id=service.id,
        checked_at=BASE_TIME,
        status_code=None,
        response_time=5000.0,
    )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert len(records) == 1
    assert records[0].status_code is None
    assert records[0].response_time == pytest.approx(5000.0)
    assert not records[0].is_healthy


async def test_analytics_records_ordering(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Ordering",
    )

    for minutes in [30, 10, 20]:
        await create_check(
            db_session,
            service_id=service.id,
            checked_at=BASE_TIME + timedelta(minutes=minutes),
        )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert [record.checked_at for record in records] == [
        BASE_TIME + timedelta(minutes=10),
        BASE_TIME + timedelta(minutes=20),
        BASE_TIME + timedelta(minutes=30),
    ]


async def test_analytics_ordering_with_same_timestamp(
    db_session: AsyncSession,
) -> None:
    service = await create_service(
        db_session,
        name="Analytics Same Timestamp",
    )

    for response_time in [300.0, 100.0, 200.0]:
        await create_check(
            db_session,
            service_id=service.id,
            checked_at=BASE_TIME,
            response_time=response_time,
        )

    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert [record.response_time for record in records] == [
        300.0,
        100.0,
        200.0,
    ]


async def test_analytics_empty_results(
    db_session: AsyncSession,
) -> None:
    repository = SqlAlchemyAnalyticsRepository(db_session)

    records = await repository.get_records(
        start_at=BASE_TIME,
        end_at=BASE_TIME + timedelta(hours=1),
    )

    assert records == []


@pytest.mark.parametrize("hours", [0, -1])
async def test_analytics_invalid_date_range(
    db_session: AsyncSession,
    hours: int,
) -> None:
    repository = SqlAlchemyAnalyticsRepository(db_session)

    with pytest.raises(
        ValueError,
        match="start_at must be earlier than end_at",
    ):
        await repository.get_records(
            start_at=BASE_TIME,
            end_at=BASE_TIME + timedelta(hours=hours),
        )
