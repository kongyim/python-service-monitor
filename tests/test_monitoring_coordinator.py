import asyncio
from unittest.mock import AsyncMock

import pytest

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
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


def test_coordinator_initially_not_draining(
    coordinator: MonitoringCoordinator,
) -> None:
    assert not coordinator.is_draining


def test_begin_draining(
    coordinator: MonitoringCoordinator,
) -> None:
    coordinator.begin_draining()

    assert coordinator.is_draining


async def test_rejects_monitoring_when_draining(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    coordinator.begin_draining()

    with pytest.raises(
        MonitoringShuttingDownError,
        match="Monitoring is shutting down",
    ):
        await coordinator.run(monitoring_service)

    monitoring_service.run.assert_not_awaited()

    assert not coordinator.is_running


async def test_wait_until_idle_returns_immediately(
    coordinator: MonitoringCoordinator,
) -> None:
    coordinator.begin_draining()

    await asyncio.wait_for(
        coordinator.wait_until_idle(),
        timeout=1,
    )

    assert not coordinator.is_running


async def test_draining_allows_existing_run_to_finish(
    coordinator: MonitoringCoordinator,
    monitoring_service: AsyncMock,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_run(*, max_concurrency: int):
        started.set()
        await release.wait()

        return monitoring_service.run.return_value

    monitoring_service.run.side_effect = slow_run

    task = asyncio.create_task(coordinator.run(monitoring_service))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        coordinator.begin_draining()

        assert coordinator.is_draining
        assert coordinator.is_running

        with pytest.raises(MonitoringShuttingDownError):
            await coordinator.run(monitoring_service)

        with pytest.raises(TimeoutError):
            await asyncio.wait_for(
                coordinator.wait_until_idle(),
                timeout=0.05,
            )

    finally:
        release.set()
        await asyncio.wait_for(task, timeout=2)

    await asyncio.wait_for(
        coordinator.wait_until_idle(),
        timeout=2,
    )

    assert not coordinator.is_running
    assert coordinator.is_draining

    monitoring_service.run.assert_awaited_once()
