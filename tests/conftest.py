from collections.abc import AsyncIterator, Generator, Iterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.analytics.models import AnalyticsRecord
from service_monitor.api.app import create_app
from service_monitor.api.dependencies import (
    get_analytics_repository,
    get_check_repository,
    get_db_session,
    get_service_repository,
)
from service_monitor.config import get_services
from service_monitor.models import Service, ServiceConfig
from service_monitor.protocols import AnalyticsRepository
from service_monitor.settings import get_settings
from tests.fakes.check_repository import (
    FakeCheckRepository,
)
from tests.fakes.service_repository import FakeServiceRepository


@pytest.fixture
def service_config() -> ServiceConfig:
    return ServiceConfig(
        name="Test Service",
        url="https://example.com",
    )


@pytest_asyncio.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(
        transport=transport,
    ) as client:
        yield client


@pytest.fixture
def fake_repository() -> FakeServiceRepository:
    now = datetime.now(UTC)

    services = [
        Service(
            id=index,
            name=config.name,
            url=config.url,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        for index, config in enumerate(
            get_services(),
            start=1,
        )
    ]
    return FakeServiceRepository(services)


@pytest.fixture
def mock_session() -> MagicMock:
    session = MagicMock(spec=AsyncSession)

    transaction = session.begin.return_value

    transaction.__aenter__.return_value = transaction
    transaction.__aexit__.return_value = False

    return session


@pytest.fixture
def app(
    monkeypatch: pytest.MonkeyPatch,
    fake_repository: FakeServiceRepository,
    fake_check_repository: FakeCheckRepository,
    mock_session: MagicMock,
    mock_analytics_repository: AsyncMock,
) -> Iterator[FastAPI]:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )
    get_settings.cache_clear()
    application = create_app()

    application.dependency_overrides[get_service_repository] = lambda: fake_repository

    application.dependency_overrides[get_check_repository] = lambda: (
        fake_check_repository
    )

    application.dependency_overrides[get_db_session] = lambda: mock_session

    application.dependency_overrides[get_analytics_repository] = lambda: (
        mock_analytics_repository
    )

    try:
        yield application
    finally:
        application.dependency_overrides.clear()
        get_settings.cache_clear()


@pytest_asyncio.fixture
async def api_client(
    app: FastAPI,
) -> AsyncIterator[httpx.AsyncClient]:
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            yield client


@pytest.fixture
def fake_check_repository() -> FakeCheckRepository:
    return FakeCheckRepository()


@pytest.fixture(autouse=True)
def disable_real_notifications(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[None]:
    monkeypatch.setenv("NOTIFICATIONS_ENABLED", "false")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "")

    get_settings.cache_clear()

    try:
        yield
    finally:
        get_settings.cache_clear()


@pytest.fixture
def mock_analytics_repository() -> AsyncMock:
    repository = AsyncMock(spec_set=AnalyticsRepository)

    repository.get_records.return_value = [
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=200,
            response_time=100.0,
            checked_at=datetime(2026, 12, 30, 10, tzinfo=UTC),
        ),
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=503,
            response_time=300.0,
            checked_at=datetime(2026, 12, 30, 11, tzinfo=UTC),
        ),
    ]

    return repository
