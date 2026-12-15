import asyncio

# APScheduler 3.x does not ship type stubs.
from apscheduler.schedulers.asyncio import (  # pyright: ignore[reportMissingTypeStubs]
    AsyncIOScheduler,
)

from service_monitor.application.coordinator import (
    MonitoringCoordinator,
)
from service_monitor.background.shutdown import (
    shutdown_monitoring,
    shutdown_scheduler,
)
from service_monitor.background.tracker import ScheduledJobTracker


async def test_shutdown_scheduler_not_running() -> None:
    scheduler = AsyncIOScheduler()

    await shutdown_scheduler(scheduler)

    assert not scheduler.running


async def test_shutdown_running_scheduler() -> None:
    scheduler = AsyncIOScheduler()

    scheduler.start()

    try:
        assert scheduler.running

        await asyncio.wait_for(
            shutdown_scheduler(scheduler),
            timeout=2,
        )

        assert not scheduler.running

    finally:
        if scheduler.running:
            await shutdown_scheduler(scheduler)


async def test_shutdown_without_scheduler() -> None:
    coordinator = MonitoringCoordinator()
    tracker = ScheduledJobTracker()

    await shutdown_monitoring(
        scheduler=None,
        coordinator=coordinator,
        tracker=tracker,
        timeout_seconds=1,
    )

    assert coordinator.is_draining
    assert not tracker.is_accepting
    assert tracker.active_count == 0


async def test_shutdown_allows_running_job_to_finish() -> None:
    scheduler = AsyncIOScheduler()
    coordinator = MonitoringCoordinator()
    tracker = ScheduledJobTracker()

    started = asyncio.Event()
    release = asyncio.Event()
    cleaned_up = asyncio.Event()

    async def job() -> int:
        started.set()

        try:
            await release.wait()
            return 123
        finally:
            await asyncio.sleep(0)
            cleaned_up.set()

    scheduler.start()

    task = asyncio.create_task(tracker.run(job))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        shutdown_task = asyncio.create_task(
            shutdown_monitoring(
                scheduler=scheduler,
                coordinator=coordinator,
                tracker=tracker,
                timeout_seconds=2,
            )
        )

        try:
            await asyncio.sleep(0)

            assert coordinator.is_draining
            assert not tracker.is_accepting
            assert tracker.active_count == 1
            assert not shutdown_task.done()

            release.set()

            await asyncio.wait_for(
                shutdown_task,
                timeout=3,
            )

        finally:
            release.set()
            await asyncio.gather(shutdown_task)

        assert await task == 123
        assert cleaned_up.is_set()
        assert tracker.active_count == 0
        assert not scheduler.running

    finally:
        release.set()

        await asyncio.gather(
            task,
            return_exceptions=True,
        )

        if scheduler.running:
            await shutdown_scheduler(scheduler)


async def test_shutdown_cancels_job_after_timeout() -> None:
    scheduler = AsyncIOScheduler()
    coordinator = MonitoringCoordinator()
    tracker = ScheduledJobTracker()

    started = asyncio.Event()
    cleaned_up = asyncio.Event()

    async def job() -> None:
        started.set()

        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned_up.set()

    scheduler.start()

    task = asyncio.create_task(tracker.run(job))

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        await asyncio.wait_for(
            shutdown_monitoring(
                scheduler=scheduler,
                coordinator=coordinator,
                tracker=tracker,
                timeout_seconds=0.05,
            ),
            timeout=2,
        )

        assert task.cancelled()
        assert cleaned_up.is_set()
        assert tracker.active_count == 0

        assert coordinator.is_draining
        assert not tracker.is_accepting
        assert not scheduler.running

    finally:
        if not task.done():
            task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True,
        )

        if scheduler.running:
            await shutdown_scheduler(scheduler)
