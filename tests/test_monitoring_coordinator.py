import asyncio
from unittest.mock import AsyncMock

import pytest

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.application.errors import MonitoringBusyError
from service_monitor.application.monitoring import MonitoringService


@pytest.fixture
def coordinator() -> MonitoringCoordinator:
    return MonitoringCoordinator()


@pytest.fixture
def monitoring_service() -> AsyncMock:
    return AsyncMock(spec_set=MonitoringService)


async def test_initially_not_running(
    coordinator: MonitoringCoordinator,
) -> None:
    assert not coordinator.is_running


async def test_successful_execution(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    result = await coordinator.run(
        monitoring_service,
        max_concurrency=3,
    )

    monitoring_service.run.assert_awaited_once_with(
        max_concurrency=3,
    )

    assert result is monitoring_service.run.return_value
    assert not coordinator.is_running


async def test_rejects_overlapping_execution(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_run(**kwargs: object) -> None:
        started.set()
        await release.wait()

    monitoring_service.run.side_effect = slow_run

    task = asyncio.create_task(coordinator.run(monitoring_service))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        assert coordinator.is_running

        with pytest.raises(
            MonitoringBusyError,
            match="already in progress",
        ):
            await coordinator.run(monitoring_service)

        assert monitoring_service.run.await_count == 1

    finally:
        release.set()
        await task

    assert not coordinator.is_running


async def test_releases_lock_after_failure(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    monitoring_service.run.side_effect = RuntimeError("Database failure")

    with pytest.raises(
        RuntimeError,
        match="Database failure",
    ):
        await coordinator.run(monitoring_service)

    assert not coordinator.is_running


async def test_can_run_again_after_failure(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    monitoring_service.run.side_effect = RuntimeError("Temporary failure")

    with pytest.raises(RuntimeError):
        await coordinator.run(monitoring_service)

    monitoring_service.run.side_effect = None

    await coordinator.run(monitoring_service)

    assert monitoring_service.run.await_count == 2
    assert not coordinator.is_running


async def test_releases_lock_after_cancellation(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    started = asyncio.Event()
    blocker = asyncio.Event()

    async def slow_run(**kwargs: object) -> None:
        started.set()
        await blocker.wait()

    monitoring_service.run.side_effect = slow_run

    task = asyncio.create_task(coordinator.run(monitoring_service))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        assert coordinator.is_running

    finally:
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

    assert not coordinator.is_running
