import asyncio
import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.application.coordinator import (
    MonitoringCoordinator,
)
from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.background.jobs import run_monitoring_job
from service_monitor.models import (
    CheckRun,
    MonitoringExecution,
)


@pytest.fixture
def coordinator() -> MonitoringCoordinator:
    return MonitoringCoordinator()


@pytest.fixture
def session_factory() -> MagicMock:
    session = MagicMock(spec_set=AsyncSession)

    factory = MagicMock(spec_set=async_sessionmaker)

    factory.return_value.__aenter__.return_value = session
    factory.return_value.__aexit__.return_value = False

    return factory


@pytest.fixture
def monitoring_service() -> AsyncMock:
    service = AsyncMock(spec_set=MonitoringService)

    now = datetime.now(UTC)

    service.run.return_value = MonitoringExecution(
        run=CheckRun(
            id=999,
            started_at=now,
            completed_at=now,
            total=0,
            up=0,
            down=0,
        ),
        results=[],
        execution_time=0.0,
    )

    return service


async def test_scheduled_job_executes_successfully(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
) -> None:
    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.jobs.MonitoringService",
            return_value=monitoring_service,
        ) as service_class:
            result = await run_monitoring_job(
                session_factory=session_factory,
                http_client=http_client,
                coordinator=coordinator,
                max_concurrency=3,
            )

    assert result is monitoring_service.run.return_value

    service_class.assert_called_once()

    monitoring_service.run.assert_awaited_once_with(
        max_concurrency=3,
    )

    session_factory.assert_called_once()

    session_factory.return_value.__aenter__.assert_awaited_once()
    session_factory.return_value.__aexit__.assert_awaited_once()

    assert not coordinator.is_running


async def test_scheduled_job_skips_when_busy(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    manual_service = AsyncMock(spec_set=MonitoringService)

    async def slow_run(**kwargs: object):
        started.set()
        await release.wait()

        return monitoring_service.run.return_value

    manual_service.run.side_effect = slow_run

    manual_task = asyncio.create_task(coordinator.run(manual_service))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        async with httpx.AsyncClient() as http_client:
            with (
                patch(
                    "service_monitor.background.jobs.MonitoringService",
                    return_value=monitoring_service,
                ),
                caplog.at_level(logging.INFO),
            ):
                result = await asyncio.wait_for(
                    run_monitoring_job(
                        session_factory=session_factory,
                        http_client=http_client,
                        coordinator=coordinator,
                    ),
                    timeout=2,
                )

        assert result is None

        monitoring_service.run.assert_not_awaited()

        assert "Scheduled monitoring skipped" in caplog.text

        assert coordinator.is_running

        session_factory.return_value.__aexit__.assert_awaited_once()

    finally:
        release.set()
        await asyncio.wait_for(manual_task, timeout=2)

    assert not coordinator.is_running


async def test_scheduled_job_propagates_unexpected_error(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
) -> None:
    monitoring_service.run.side_effect = RuntimeError("Database connection failed")

    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.jobs.MonitoringService",
            return_value=monitoring_service,
        ):
            with pytest.raises(
                RuntimeError,
                match="Database connection failed",
            ):
                await run_monitoring_job(
                    session_factory=session_factory,
                    http_client=http_client,
                    coordinator=coordinator,
                )

    assert not coordinator.is_running

    session_factory.return_value.__aexit__.assert_awaited_once()


async def test_scheduled_job_skips_during_draining(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
    caplog: pytest.LogCaptureFixture,
) -> None:
    coordinator.begin_draining()

    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.jobs.MonitoringService",
            return_value=monitoring_service,
        ):
            with caplog.at_level(logging.INFO):
                result = await run_monitoring_job(
                    session_factory=session_factory,
                    http_client=http_client,
                    coordinator=coordinator,
                    max_concurrency=5,
                )

    assert result is None

    monitoring_service.run.assert_not_awaited()

    assert "monitoring is shutting down" in caplog.text

    session_factory.return_value.__aexit__.assert_awaited_once()

    assert not coordinator.is_running
