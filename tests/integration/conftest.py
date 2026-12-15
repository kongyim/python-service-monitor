from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.api.app import create_app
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
            config.attributes["configure_logging"] = False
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


@pytest_asyncio.fixture
async def integration_session_factory(
    migrated_database: str,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_db_engine(migrated_database)

    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()

            try:
                session_factory = async_sessionmaker(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode=("create_savepoint"),
                )

                yield session_factory

            finally:
                if transaction.is_active:
                    await transaction.rollback()

    finally:
        await engine.dispose()


@pytest.fixture
def integration_http_transport() -> httpx.MockTransport:

    def handler(
        request: httpx.Request,
    ) -> httpx.Response:

        host = request.url.host

        if host == "google.com":
            return httpx.Response(200)

        if host == "github.com":
            return httpx.Response(200)

        if host == "unavailable.example":
            return httpx.Response(503)

        if host == "timeout.example":
            raise httpx.ReadTimeout(
                "Request timed out",
                request=request,
            )

        if host == "invalid.example":
            raise httpx.ConnectError(
                "Connection failed",
                request=request,
            )

        raise AssertionError(f"Unexpected HTTP request: {request.url}")

    return httpx.MockTransport(handler)


@pytest_asyncio.fixture
async def integration_app(
    migrated_database: str,
    integration_session_factory: async_sessionmaker[AsyncSession],
    integration_http_transport: httpx.MockTransport,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[FastAPI]:

    monkeypatch.setenv(
        "DATABASE_URL",
        migrated_database,
    )

    get_settings.cache_clear()

    try:
        app = create_app()

        async with LifespanManager(app):
            async with httpx.AsyncClient(
                transport=integration_http_transport,
                timeout=5.0,
                follow_redirects=True,
            ) as monitoring_client:
                app.state.session_factory = integration_session_factory

                app.state.http_client = monitoring_client

                yield app

    finally:
        get_settings.cache_clear()


@pytest_asyncio.fixture
async def integration_client(
    integration_app: FastAPI,
) -> AsyncIterator[httpx.AsyncClient]:

    transport = httpx.ASGITransport(
        app=integration_app,
    )

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client
