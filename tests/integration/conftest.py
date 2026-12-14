from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.engine import create_db_engine
from service_monitor.settings import get_settings
from tests.integration.settings import TestDatabaseSettings


@pytest.fixture(scope="session")
def test_database_url() -> str:
    settings = TestDatabaseSettings()  # pyright: ignore[reportCallIssue]

    return settings.get_safe_database_url()


@pytest.fixture(scope="session")
def migrated_database(
    test_database_url: str,
) -> str:
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv(
            "DATABASE_URL",
            test_database_url,
        )

        get_settings.cache_clear()

        try:
            config = Config("alembic.ini")

            command.upgrade(config, "head")
        finally:
            get_settings.cache_clear()

    return test_database_url


@pytest_asyncio.fixture
async def db_session(
    migrated_database: str,
) -> AsyncIterator[AsyncSession]:
    engine = create_db_engine(migrated_database)

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()

            try:
                async with AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    yield session
            finally:
                if transaction.is_active:
                    await transaction.rollback()
    finally:
        await engine.dispose()
