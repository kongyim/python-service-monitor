import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from service_monitor.db.base import Base
from service_monitor.db.models import ServiceORM
from service_monitor.repositories.services import SqlAlchemyServiceRepository

pytestmark = pytest.mark.integration


async def test_models_match_migration_schema(db_session: AsyncSession) -> None:
    def check_schema(connection: Connection) -> None:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        )
        assert compare_metadata(context, Base.metadata) == []

    connection = await db_session.connection()
    await connection.run_sync(check_schema)


async def test_session_exit_rolls_back_uncommitted_writes(
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with integration_session_factory() as session:
        await SqlAlchemyServiceRepository(session).create(
            "Uncommitted", "https://example.com"
        )

    async with integration_session_factory() as session:
        assert (
            await SqlAlchemyServiceRepository(session).get_by_name("Uncommitted")
            is None
        )


async def test_database_connection(
    db_session: AsyncSession,
) -> None:
    result = await db_session.scalar(text("SELECT 1"))

    assert result == 1


async def test_correct_database(
    db_session: AsyncSession,
) -> None:
    database_name = await db_session.scalar(text("SELECT current_database()"))

    assert database_name == "service_monitor_test"


async def test_correct_database_user(
    db_session: AsyncSession,
) -> None:
    username = await db_session.scalar(text("SELECT current_user"))

    assert username == "monitor_test"


async def test_migrations_applied(
    db_session: AsyncSession,
) -> None:
    result = await db_session.execute(
        text("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            """)
    )

    tables = set(result.scalars().all())

    assert {
        "services",
        "check_runs",
        "check_results",
        "alembic_version",
    }.issubset(tables)


async def test_database_starts_empty(
    db_session: AsyncSession,
) -> None:
    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 0


async def test_insert_and_flush(
    db_session: AsyncSession,
) -> None:
    service = ServiceORM(
        name="Flush Test",
        url="https://example.com",
    )

    db_session.add(service)

    await db_session.flush()

    assert service.id is not None

    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 1


async def test_flush_data_is_rolled_back(
    db_session: AsyncSession,
) -> None:
    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 0


async def test_session_commit(
    db_session: AsyncSession,
) -> None:
    service = ServiceORM(
        name="Commit Test",
        url="https://example.com",
    )

    db_session.add(service)

    await db_session.commit()

    assert service.id is not None

    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 1


async def test_committed_data_is_rolled_back(
    db_session: AsyncSession,
) -> None:
    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 0


async def test_session_rollback(
    db_session: AsyncSession,
) -> None:
    service = ServiceORM(
        name="Rollback Test",
        url="https://example.com",
    )

    db_session.add(service)

    await db_session.flush()

    await db_session.rollback()

    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 0
