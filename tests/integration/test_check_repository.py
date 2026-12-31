from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
)
from service_monitor.models import (
    CheckHistoryFilter,
    CheckResult,
    CheckRun,
    Service,
    ServiceCheckResult,
    ServiceStatus,
)
from service_monitor.repositories.checks import (
    SqlAlchemyCheckRepository,
)
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)

pytestmark = pytest.mark.integration

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def service_repository(
    db_session: AsyncSession,
) -> SqlAlchemyServiceRepository:
    return SqlAlchemyServiceRepository(db_session)


@pytest.fixture
def check_repository(
    db_session: AsyncSession,
) -> SqlAlchemyCheckRepository:
    return SqlAlchemyCheckRepository(db_session)


def make_result(
    service: Service,
    status_code: int | None = 200,
    response_time: float = 100.0,
    error: str | None = None,
) -> ServiceCheckResult:
    return ServiceCheckResult(
        service_id=service.id,
        result=CheckResult(
            name=service.name,
            url=service.url,
            status_code=status_code,
            response_time=response_time,
            error=error,
        ),
    )


@dataclass(frozen=True, slots=True)
class SeededHistory:
    google: Service
    github: Service
    runs: list[CheckRun]


@pytest.fixture
async def seeded_history(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> SeededHistory:
    google = await service_repository.create(
        "Google",
        "https://google.com",
    )

    github = await service_repository.create(
        "GitHub",
        "https://github.com",
    )

    codes = [200, 503, None, 204, 404]

    runs: list[CheckRun] = []

    for index, code in enumerate(codes):
        checked_at = BASE_TIME + timedelta(days=index)

        results = [
            make_result(
                google,
                status_code=code,
                response_time=(index + 1) * 100.0,
                error=("Request timed out" if code is None else None),
            ),
            make_result(
                github,
                status_code=200,
                response_time=150.0,
            ),
        ]

        run = await check_repository.create_run(
            started_at=checked_at - timedelta(seconds=1),
            completed_at=checked_at,
            results=results,
        )

        runs.append(run)

        statement = (
            update(CheckResultORM)
            .where(CheckResultORM.check_run_id == run.id)
            .values(checked_at=checked_at)
        )

        await db_session.execute(statement)

    await db_session.flush()

    db_session.expunge_all()

    return SeededHistory(
        google=google,
        github=github,
        runs=runs,
    )


async def test_create_successful_run(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
) -> None:
    google = await service_repository.create(
        "Google",
        "https://google.com",
    )

    run = await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME + timedelta(seconds=1),
        results=[make_result(google, 200, 100.0)],
    )

    assert run.id > 0
    assert run.total == 1
    assert run.up == 1
    assert run.down == 0
    assert run.started_at == BASE_TIME
    assert run.completed_at == (BASE_TIME + timedelta(seconds=1))


async def test_create_mixed_run(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
) -> None:
    google = await service_repository.create(
        "Google",
        "https://google.com",
    )

    github = await service_repository.create(
        "GitHub",
        "https://github.com",
    )

    run = await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME + timedelta(seconds=1),
        results=[
            make_result(google, 200, 100.0),
            make_result(github, 503, 200.0),
        ],
    )

    assert run.total == 2
    assert run.up == 1
    assert run.down == 1


async def test_create_empty_run(
    check_repository: SqlAlchemyCheckRepository,
) -> None:
    run = await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME,
        results=[],
    )

    assert run.id > 0
    assert run.total == 0
    assert run.up == 0
    assert run.down == 0


async def test_run_and_results_persisted(
    seeded_history: SeededHistory,
    db_session: AsyncSession,
) -> None:
    run_count = await db_session.scalar(select(func.count()).select_from(CheckRunORM))

    result_count = await db_session.scalar(
        select(func.count()).select_from(CheckResultORM)
    )

    assert run_count == 5
    assert result_count == 10

    run = seeded_history.runs[0]

    statement = select(CheckResultORM.service_id).where(
        CheckResultORM.check_run_id == run.id
    )

    result = await db_session.scalars(statement)

    assert set(result.all()) == {
        seeded_history.google.id,
        seeded_history.github.id,
    }


async def test_get_runs_empty(
    check_repository: SqlAlchemyCheckRepository,
) -> None:
    page = await check_repository.get_runs()

    assert page.items == []
    assert page.total == 0
    assert page.offset == 0
    assert page.limit == 20


async def test_get_runs_ordering(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_runs()

    assert page.total == 5

    assert [run.id for run in page.items] == [
        run.id for run in reversed(seeded_history.runs)
    ]


async def test_get_runs_first_page(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_runs(
        offset=0,
        limit=2,
    )

    assert page.total == 5
    assert page.offset == 0
    assert page.limit == 2

    assert [run.id for run in page.items] == [
        seeded_history.runs[4].id,
        seeded_history.runs[3].id,
    ]


async def test_get_runs_second_page(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_runs(
        offset=2,
        limit=2,
    )

    assert page.total == 5

    assert [run.id for run in page.items] == [
        seeded_history.runs[2].id,
        seeded_history.runs[1].id,
    ]


async def test_get_runs_beyond_total(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_runs(
        offset=100,
        limit=10,
    )

    assert page.items == []
    assert page.total == 5
    assert page.offset == 100


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 20),
        (0, 0),
    ],
)
async def test_get_runs_invalid_pagination(
    check_repository: SqlAlchemyCheckRepository,
    offset: int,
    limit: int,
) -> None:
    with pytest.raises(ValueError):
        await check_repository.get_runs(
            offset=offset,
            limit=limit,
        )


async def test_get_run_details(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    run = seeded_history.runs[0]

    detail = await check_repository.get_run_by_id(run.id)

    assert detail is not None
    assert detail.run == run
    assert len(detail.results) == 2

    google, github = detail.results

    assert google.service_id == (seeded_history.google.id)

    assert google.service_name == "Google"
    assert google.service_url == "https://google.com"
    assert google.status_code == 200
    assert google.response_time == 100.0

    assert github.service_id == (seeded_history.github.id)

    assert github.service_name == "GitHub"
    assert github.response_time == 150.0

    assert google.id < github.id


async def test_get_run_not_found(
    check_repository: SqlAlchemyCheckRepository,
) -> None:
    detail = await check_repository.get_run_by_id(999999)

    assert detail is None


async def test_run_details_timeout(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    run = seeded_history.runs[2]

    detail = await check_repository.get_run_by_id(run.id)

    assert detail is not None

    google = detail.results[0]

    assert google.status_code is None
    assert google.status == ServiceStatus.DOWN
    assert google.is_healthy is False
    assert google.error == "Request timed out"
    assert google.response_time == 300.0


async def test_get_service_history(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(),
    )

    assert page.total == 5

    assert [result.status_code for result in page.items] == [404, 204, None, 503, 200]

    assert all(result.service_id == seeded_history.google.id for result in page.items)


async def test_filter_healthy_results(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(
            status=ServiceStatus.UP,
        ),
    )

    assert page.total == 2

    assert [result.status_code for result in page.items] == [204, 200]


async def test_filter_unhealthy_results(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(
            status=ServiceStatus.DOWN,
        ),
    )

    assert page.total == 3

    assert [result.status_code for result in page.items] == [404, None, 503]


async def test_history_date_range(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(
            start_at=BASE_TIME + timedelta(days=1),
            end_at=BASE_TIME + timedelta(days=4),
        ),
    )

    assert page.total == 3

    assert [result.status_code for result in page.items] == [204, None, 503]


async def test_history_combined_filters(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(
            status=ServiceStatus.DOWN,
            start_at=BASE_TIME + timedelta(days=1),
            end_at=BASE_TIME + timedelta(days=4),
        ),
    )

    assert page.total == 2

    assert [result.status_code for result in page.items] == [None, 503]


async def test_history_pagination(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(),
        offset=1,
        limit=2,
    )

    assert page.total == 5
    assert page.offset == 1
    assert page.limit == 2

    assert [result.status_code for result in page.items] == [204, None]


async def test_empty_service_history(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
) -> None:
    service = await service_repository.create(
        "New Service",
        "https://example.com",
    )

    page = await check_repository.get_service_checks(
        service.id,
        filters=CheckHistoryFilter(),
    )

    assert page.total == 0
    assert page.items == []


async def test_history_past_last_page_keeps_filtered_total(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    page = await check_repository.get_service_checks(
        seeded_history.google.id,
        filters=CheckHistoryFilter(status=ServiceStatus.DOWN),
        offset=100,
        limit=2,
    )

    assert page.items == []
    assert page.total == 3
    assert page.offset == 100
    assert page.limit == 2


@pytest.mark.parametrize(
    ("offset", "limit"),
    [
        (-1, 20),
        (0, 0),
    ],
)
async def test_history_invalid_pagination(
    check_repository: SqlAlchemyCheckRepository,
    offset: int,
    limit: int,
) -> None:
    with pytest.raises(ValueError):
        await check_repository.get_service_checks(
            1,
            filters=CheckHistoryFilter(),
            offset=offset,
            limit=limit,
        )


async def test_mixed_service_statistics(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(seeded_history.google.id)

    assert stats.service_id == (seeded_history.google.id)

    assert stats.total_checks == 5
    assert stats.up == 2
    assert stats.down == 3

    assert stats.success_rate == pytest.approx(40.0)

    assert stats.avg_response_time == pytest.approx(300.0)

    assert stats.min_response_time == 100.0
    assert stats.max_response_time == 500.0

    assert stats.avg_healthy_response_time == pytest.approx(250.0)


async def test_all_healthy_statistics(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(seeded_history.github.id)

    assert stats.total_checks == 5
    assert stats.up == 5
    assert stats.down == 0

    assert stats.success_rate == 100.0
    assert stats.avg_response_time == 150.0
    assert stats.min_response_time == 150.0
    assert stats.max_response_time == 150.0
    assert stats.avg_healthy_response_time == 150.0


async def test_all_unhealthy_statistics(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(
        seeded_history.google.id,
        start_at=BASE_TIME + timedelta(days=1),
        end_at=BASE_TIME + timedelta(days=3),
    )

    assert stats.total_checks == 2
    assert stats.up == 0
    assert stats.down == 2

    assert stats.success_rate == 0.0
    assert stats.avg_response_time == 250.0
    assert stats.min_response_time == 200.0
    assert stats.max_response_time == 300.0

    assert stats.avg_healthy_response_time is None


async def test_empty_service_statistics(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
) -> None:
    service = await service_repository.create(
        "New Service",
        "https://example.com",
    )

    stats = await check_repository.get_service_stats(service.id)

    assert stats.service_id == service.id
    assert stats.total_checks == 0
    assert stats.up == 0
    assert stats.down == 0

    assert stats.success_rate is None
    assert stats.avg_response_time is None
    assert stats.min_response_time is None
    assert stats.max_response_time is None
    assert stats.avg_healthy_response_time is None


async def test_statistics_date_range(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(
        seeded_history.google.id,
        start_at=BASE_TIME + timedelta(days=1),
        end_at=BASE_TIME + timedelta(days=4),
    )

    assert stats.total_checks == 3
    assert stats.up == 1
    assert stats.down == 2

    assert stats.success_rate == pytest.approx(100 / 3)

    assert stats.avg_response_time == 300.0
    assert stats.min_response_time == 200.0
    assert stats.max_response_time == 400.0
    assert stats.avg_healthy_response_time == 400.0


async def test_statistics_no_matching_dates(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(
        seeded_history.google.id,
        start_at=BASE_TIME + timedelta(days=100),
    )

    assert stats.total_checks == 0
    assert stats.up == 0
    assert stats.down == 0

    assert stats.success_rate is None
    assert stats.avg_response_time is None
    assert stats.min_response_time is None
    assert stats.max_response_time is None
    assert stats.avg_healthy_response_time is None


async def test_statistics_end_date_only(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    stats = await check_repository.get_service_stats(
        seeded_history.google.id,
        end_at=BASE_TIME + timedelta(days=2),
    )

    assert stats.total_checks == 2
    assert stats.up == 1
    assert stats.down == 1

    assert stats.success_rate == 50.0
    assert stats.avg_response_time == 150.0
    assert stats.min_response_time == 100.0
    assert stats.max_response_time == 200.0
    assert stats.avg_healthy_response_time == 100.0


async def test_get_latest_statuses_empty_input(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    statuses = await check_repository.get_latest_statuses([])

    assert statuses == {}


async def test_get_latest_statuses_no_history(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
) -> None:
    service = await service_repository.create(
        "New Service",
        "https://example.com",
    )

    statuses = await check_repository.get_latest_statuses([service.id])

    assert statuses == {}


async def test_get_latest_statuses_multiple_services(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    statuses = await check_repository.get_latest_statuses(
        [
            seeded_history.google.id,
            seeded_history.github.id,
        ]
    )

    assert statuses == {
        seeded_history.google.id: ServiceStatus.DOWN,
        seeded_history.github.id: ServiceStatus.UP,
    }

    assert all(isinstance(status, ServiceStatus) for status in statuses.values())


async def test_get_latest_statuses_requested_services_only(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    statuses = await check_repository.get_latest_statuses([seeded_history.github.id])

    assert statuses == {
        seeded_history.github.id: ServiceStatus.UP,
    }


async def test_get_latest_statuses_unknown_service(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    statuses = await check_repository.get_latest_statuses([999999])

    assert statuses == {}


async def test_get_latest_statuses_duplicate_ids(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
) -> None:
    service_id = seeded_history.google.id

    statuses = await check_repository.get_latest_statuses(
        [service_id, service_id, service_id]
    )

    assert statuses == {
        service_id: ServiceStatus.DOWN,
    }


async def test_get_latest_statuses_mixed_history(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
    seeded_history: SeededHistory,
) -> None:
    new_service = await service_repository.create(
        "New Service",
        "https://example.com",
    )

    statuses = await check_repository.get_latest_statuses(
        [
            seeded_history.google.id,
            seeded_history.github.id,
            new_service.id,
            999999,
        ]
    )

    assert statuses == {
        seeded_history.google.id: ServiceStatus.DOWN,
        seeded_history.github.id: ServiceStatus.UP,
    }

    assert statuses.get(new_service.id) is None


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (100, ServiceStatus.DOWN),
        (199, ServiceStatus.DOWN),
        (200, ServiceStatus.UP),
        (204, ServiceStatus.UP),
        (299, ServiceStatus.UP),
        (300, ServiceStatus.DOWN),
        (404, ServiceStatus.DOWN),
        (503, ServiceStatus.DOWN),
        (599, ServiceStatus.DOWN),
        (None, ServiceStatus.DOWN),
    ],
)
async def test_get_latest_statuses_classification(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
    status_code: int | None,
    expected: ServiceStatus,
) -> None:
    service = await service_repository.create(
        "Test Service",
        "https://example.com",
    )

    await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME + timedelta(seconds=1),
        results=[
            make_result(
                service,
                status_code=status_code,
            )
        ],
    )

    statuses = await check_repository.get_latest_statuses([service.id])

    assert statuses[service.id] is expected


async def test_get_latest_statuses_same_timestamp(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Test Service",
        "https://example.com",
    )

    for status_code in (200, 503):
        await check_repository.create_run(
            started_at=BASE_TIME - timedelta(seconds=1),
            completed_at=BASE_TIME,
            results=[
                make_result(
                    service,
                    status_code=status_code,
                )
            ],
        )

    await db_session.execute(
        update(CheckResultORM)
        .where(CheckResultORM.service_id == service.id)
        .values(checked_at=BASE_TIME)
    )

    await db_session.flush()

    statuses = await check_repository.get_latest_statuses([service.id])

    assert statuses == {
        service.id: ServiceStatus.DOWN,
    }


async def test_get_latest_statuses_timestamp_priority(
    check_repository: SqlAlchemyCheckRepository,
    service_repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Test Service",
        "https://example.com",
    )

    for checked_at, status_code in (
        (BASE_TIME + timedelta(minutes=5), 200),
        (BASE_TIME, 503),
    ):
        run = await check_repository.create_run(
            started_at=checked_at - timedelta(seconds=1),
            completed_at=checked_at,
            results=[
                make_result(
                    service,
                    status_code=status_code,
                )
            ],
        )

        await db_session.execute(
            update(CheckResultORM)
            .where(CheckResultORM.check_run_id == run.id)
            .values(checked_at=checked_at)
        )

    await db_session.flush()

    statuses = await check_repository.get_latest_statuses([service.id])

    assert statuses == {
        service.id: ServiceStatus.UP,
    }


async def test_get_latest_statuses_query_count(
    check_repository: SqlAlchemyCheckRepository,
    seeded_history: SeededHistory,
    db_session: AsyncSession,
) -> None:
    connection = await db_session.connection()
    statements: list[str] = []

    def before_cursor_execute(
        conn: object,
        cursor: object,
        statement: str,
        parameters: object,
        context: object,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(
        connection.sync_connection,
        "before_cursor_execute",
        before_cursor_execute,
    )

    try:
        empty = await check_repository.get_latest_statuses([])

        assert empty == {}
        assert statements == []

        statuses = await check_repository.get_latest_statuses(
            [
                seeded_history.google.id,
                seeded_history.github.id,
            ]
        )

        assert len(statuses) == 2
        assert len(statements) == 1

    finally:
        event.remove(
            connection.sync_connection,
            "before_cursor_execute",
            before_cursor_execute,
        )
