from datetime import UTC, datetime, timedelta

import pytest
from psycopg.errors import (
    CheckViolation,
    ForeignKeyViolation,
    UniqueViolation,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.errors import (
    is_duplicate_service_name,
)
from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
)
from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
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
    service_id: int,
    *,
    status_code: int | None = 200,
    response_time: float = 100.0,
) -> ServiceCheckResult:
    return ServiceCheckResult(
        service_id=service_id,
        result=CheckResult(
            name="Test Service",
            url="https://example.com",
            status_code=status_code,
            response_time=response_time,
            error=None,
        ),
    )


async def count_runs(
    session: AsyncSession,
) -> int:
    return await session.scalar(select(func.count()).select_from(CheckRunORM)) or 0


async def count_results(
    session: AsyncSession,
) -> int:
    return await session.scalar(select(func.count()).select_from(CheckResultORM)) or 0


async def test_invalid_run_foreign_key(
    service_repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            record = CheckResultORM(
                service_id=service.id,
                check_run_id=-1,
                status_code=200,
                response_time=100.0,
                error=None,
            )

            db_session.add(record)

            await db_session.flush()

    assert isinstance(
        exc_info.value.orig,
        ForeignKeyViolation,
    )

    assert await count_results(db_session) == 0


async def test_partial_failure_rolls_back_run(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(service.id),
                    make_result(-1),
                ],
            )

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0

    stored = await service_repository.get_by_id(service.id)

    assert stored is not None


async def test_duplicate_service_in_same_run(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(service.id),
                    make_result(service.id),
                ],
            )

    error = exc_info.value

    assert isinstance(error.orig, UniqueViolation)

    assert error.orig.sqlstate == "23505"

    assert error.orig.diag.constraint_name == ("uq_check_results_run_service")

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0


async def test_same_service_in_different_runs(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    first = await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME,
        results=[make_result(service.id)],
    )

    second = await check_repository.create_run(
        started_at=BASE_TIME + timedelta(days=1),
        completed_at=BASE_TIME + timedelta(days=1),
        results=[make_result(service.id)],
    )

    assert first.id != second.id

    assert await count_runs(db_session) == 2
    assert await count_results(db_session) == 2


async def test_unrelated_unique_violation(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(service.id),
                    make_result(service.id),
                ],
            )

    assert isinstance(
        exc_info.value.orig,
        UniqueViolation,
    )

    assert not is_duplicate_service_name(exc_info.value)


async def test_negative_response_time(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(
                        service.id,
                        response_time=-100.0,
                    ),
                ],
            )

    error = exc_info.value

    assert isinstance(error.orig, CheckViolation)

    assert error.orig.sqlstate == "23514"

    assert error.orig.diag.constraint_name == ("ck_check_results_response_time")

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0


@pytest.mark.parametrize(
    "status_code",
    [99, 600],
)
async def test_invalid_status_code(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
    status_code: int,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(
                        service.id,
                        status_code=status_code,
                    ),
                ],
            )

    error = exc_info.value

    assert isinstance(error.orig, CheckViolation)

    assert error.orig.diag.constraint_name == ("ck_check_results_status_code")

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0


@pytest.mark.parametrize(
    "status_code",
    [100, 599, None],
)
async def test_valid_status_code_boundaries(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
    status_code: int | None,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    run = await check_repository.create_run(
        started_at=BASE_TIME,
        completed_at=BASE_TIME,
        results=[
            make_result(
                service.id,
                status_code=status_code,
                response_time=0.0,
            ),
        ],
    )

    assert run.total == 1
    assert run.up == 0
    assert run.down == 1

    assert await count_results(db_session) == 1


async def test_negative_run_counts(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            run = CheckRunORM(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                total=-1,
                up=0,
                down=-1,
            )

            db_session.add(run)

            await db_session.flush()

    error = exc_info.value

    assert isinstance(error.orig, CheckViolation)

    assert error.orig.diag.constraint_name == ("ck_check_runs_non_negative_counts")

    assert await count_runs(db_session) == 0


async def test_run_total_mismatch(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            run = CheckRunORM(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                total=10,
                up=3,
                down=2,
            )

            db_session.add(run)

            await db_session.flush()

    error = exc_info.value

    assert isinstance(error.orig, CheckViolation)

    assert error.orig.diag.constraint_name == ("ck_check_runs_total_matches_counts")

    assert await count_runs(db_session) == 0


async def test_invalid_run_timestamps(
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=(BASE_TIME - timedelta(seconds=1)),
                results=[],
            )

    error = exc_info.value

    assert isinstance(error.orig, CheckViolation)

    assert error.orig.diag.constraint_name == ("ck_check_runs_valid_timestamps")

    assert await count_runs(db_session) == 0


async def test_recover_after_failed_run(
    service_repository: SqlAlchemyServiceRepository,
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    service = await service_repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(
                        service.id,
                        response_time=-1.0,
                    ),
                ],
            )

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0

    async with db_session.begin_nested():
        run = await check_repository.create_run(
            started_at=BASE_TIME,
            completed_at=BASE_TIME,
            results=[
                make_result(
                    service.id,
                    response_time=100.0,
                ),
            ],
        )

    assert run.total == 1
    assert run.up == 1

    assert await count_runs(db_session) == 1
    assert await count_results(db_session) == 1


async def test_invalid_service_foreign_key(
    check_repository: SqlAlchemyCheckRepository,
    db_session: AsyncSession,
) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await check_repository.create_run(
                started_at=BASE_TIME,
                completed_at=BASE_TIME,
                results=[
                    make_result(-1),
                ],
            )

    error = exc_info.value

    assert isinstance(
        error.orig,
        ForeignKeyViolation,
    )

    assert error.orig.sqlstate == "23503"

    assert await count_runs(db_session) == 0
    assert await count_results(db_session) == 0
