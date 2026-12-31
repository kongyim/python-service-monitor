from collections.abc import Iterator
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from service_monitor.aws.lambda_handler import (
    lambda_handler,
    run_scheduled_monitoring,
)
from service_monitor.settings import Settings


@dataclass
class LambdaMocks:
    engine: MagicMock
    create_engine: MagicMock
    create_session_factory: MagicMock
    http_client: MagicMock
    coordinator: MagicMock
    run_job: AsyncMock


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url=("postgresql+psycopg://test:test@localhost/test"),
        monitoring_max_concurrency=3,
        notifications_enabled=False,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )


@pytest.fixture
def lambda_mocks() -> Iterator[LambdaMocks]:
    module = "service_monitor.aws.lambda_handler"

    engine = MagicMock(spec=AsyncEngine)

    with (
        patch(
            "service_monitor.db.session.create_db_engine",
            return_value=engine,
        ) as create_engine,
        patch(
            "service_monitor.db.session.create_session_factory",
        ) as create_session_factory,
        patch(
            f"{module}.httpx.AsyncClient",
        ) as http_client,
        patch(
            f"{module}.MonitoringCoordinator",
        ) as coordinator,
        patch(
            f"{module}.run_monitoring_job",
            new_callable=AsyncMock,
        ) as run_job,
    ):
        yield LambdaMocks(
            engine=engine,
            create_engine=create_engine,
            create_session_factory=create_session_factory,
            http_client=http_client,
            coordinator=coordinator,
            run_job=run_job,
        )


async def test_successful_scheduled_monitoring(
    settings: Settings,
    lambda_mocks: LambdaMocks,
) -> None:
    execution = MagicMock()

    execution.run.id = 42
    execution.run.total = 8
    execution.run.up = 6
    execution.run.down = 2

    lambda_mocks.run_job.return_value = execution

    result = await run_scheduled_monitoring(settings)

    assert result == {
        "status": "completed",
        "run_id": 42,
        "total": 8,
        "up": 6,
        "down": 2,
    }

    lambda_mocks.create_engine.assert_called_once_with(
        settings.database_url,
        echo=False,
    )

    lambda_mocks.create_session_factory.assert_called_once_with(
        lambda_mocks.engine,
    )

    lambda_mocks.run_job.assert_awaited_once_with(
        session_factory=(lambda_mocks.create_session_factory.return_value),
        http_client=(lambda_mocks.http_client.return_value.__aenter__.return_value),
        coordinator=lambda_mocks.coordinator.return_value,
        max_concurrency=3,
    )

    lambda_mocks.engine.dispose.assert_awaited_once_with()


async def test_skipped_scheduled_monitoring(
    settings: Settings,
    lambda_mocks: LambdaMocks,
) -> None:
    lambda_mocks.run_job.return_value = None

    result = await run_scheduled_monitoring(settings)

    assert result == {
        "status": "skipped",
    }

    lambda_mocks.engine.dispose.assert_awaited_once_with()


async def test_monitoring_failure_disposes_engine(
    settings: Settings,
    lambda_mocks: LambdaMocks,
) -> None:
    lambda_mocks.run_job.side_effect = RuntimeError(
        "Monitoring failed",
    )

    with pytest.raises(
        RuntimeError,
        match="Monitoring failed",
    ):
        await run_scheduled_monitoring(settings)

    lambda_mocks.engine.dispose.assert_awaited_once_with()

    (lambda_mocks.http_client.return_value.__aexit__.assert_awaited_once())


async def test_session_factory_failure_disposes_engine(
    settings: Settings,
    lambda_mocks: LambdaMocks,
) -> None:
    lambda_mocks.create_session_factory.side_effect = RuntimeError(
        "Session factory failed",
    )

    with pytest.raises(
        RuntimeError,
        match="Session factory failed",
    ):
        await run_scheduled_monitoring(settings)

    lambda_mocks.engine.dispose.assert_awaited_once_with()

    lambda_mocks.run_job.assert_not_awaited()


def test_lambda_handler(
    settings: Settings,
) -> None:
    module = "service_monitor.aws.lambda_handler"

    expected = {
        "status": "completed",
        "run_id": 42,
        "total": 8,
        "up": 6,
        "down": 2,
    }

    with (
        patch(
            f"{module}.get_settings",
            return_value=settings,
        ) as get_settings,
        patch(
            f"{module}.configure_logging",
        ) as configure_logging,
        patch(
            f"{module}.run_scheduled_monitoring",
            new_callable=AsyncMock,
            return_value=expected,
        ) as run_monitoring,
    ):
        result = lambda_handler(
            event={},
            context=None,
        )

    assert result == expected

    get_settings.assert_called_once_with()

    configure_logging.assert_called_once_with(settings)

    run_monitoring.assert_awaited_once_with(settings)
