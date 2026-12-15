import asyncio
import logging

# APScheduler 3.x does not ship type stubs.
from apscheduler.events import (  # pyright: ignore[reportMissingTypeStubs]
    EVENT_SCHEDULER_SHUTDOWN,
    SchedulerEvent,
)
from apscheduler.schedulers.asyncio import (  # pyright: ignore[reportMissingTypeStubs]
    AsyncIOScheduler,
)

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.background.tracker import ScheduledJobTracker

logger = logging.getLogger(__name__)


async def shutdown_scheduler(
    scheduler: AsyncIOScheduler,
) -> None:
    if not scheduler.running:
        return

    shutdown_event = asyncio.Event()

    def on_shutdown(event: SchedulerEvent) -> None:
        shutdown_event.set()

    scheduler.add_listener(  # pyright: ignore[reportUnknownMemberType]
        on_shutdown,
        EVENT_SCHEDULER_SHUTDOWN,
    )

    try:
        scheduler.shutdown(wait=False)

        await shutdown_event.wait()

    finally:
        scheduler.remove_listener(on_shutdown)  # pyright: ignore[reportUnknownMemberType]


async def shutdown_monitoring(
    scheduler: AsyncIOScheduler | None,
    coordinator: MonitoringCoordinator,
    tracker: ScheduledJobTracker,
    *,
    timeout_seconds: float,
) -> None:
    logger.info("Monitoring shutdown started")

    coordinator.begin_draining()
    tracker.stop_accepting()

    if scheduler is not None and scheduler.running:
        scheduler.pause()

    try:
        await tracker.drain(
            timeout_seconds=timeout_seconds,
        )

    finally:
        if scheduler is not None:
            await shutdown_scheduler(scheduler)

    logger.info("Monitoring shutdown completed")
