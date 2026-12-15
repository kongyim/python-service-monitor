from datetime import UTC, datetime
from functools import partial

import httpx

# APScheduler 3.x does not ship type stubs.
from apscheduler.schedulers.asyncio import (  # pyright: ignore[reportMissingTypeStubs]
    AsyncIOScheduler,
)
from apscheduler.triggers.interval import (  # pyright: ignore[reportMissingTypeStubs]
    IntervalTrigger,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.background.jobs import run_monitoring_job
from service_monitor.background.tracker import ScheduledJobTracker
from service_monitor.models import MonitoringExecution
from service_monitor.settings import Settings

MONITORING_JOB_ID = "monitoring-job"


async def tracked_monitoring_job(
    session_factory: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
    coordinator: MonitoringCoordinator,
    tracker: ScheduledJobTracker,
    *,
    max_concurrency: int = 5,
) -> MonitoringExecution | None:
    job = partial(
        run_monitoring_job,
        session_factory=session_factory,
        http_client=http_client,
        coordinator=coordinator,
        max_concurrency=max_concurrency,
    )

    return await tracker.run(job)


def create_scheduler(
    session_factory: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
    settings: Settings,
    coordinator: MonitoringCoordinator,
    tracker: ScheduledJobTracker,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=UTC)

    scheduler.add_job(  # pyright: ignore[reportUnknownMemberType]
        tracked_monitoring_job,
        trigger=IntervalTrigger(
            # APScheduler forwards seconds to timedelta, which accepts floats.
            seconds=settings.monitoring_interval_seconds,  # pyright: ignore[reportArgumentType]
            timezone=UTC,
        ),
        id=MONITORING_JOB_ID,
        name="Website and API Monitoring",
        kwargs={
            "session_factory": session_factory,
            "http_client": http_client,
            "coordinator": coordinator,
            "tracker": tracker,
            "max_concurrency": settings.monitoring_max_concurrency,
        },
        max_instances=1,
        coalesce=True,
        misfire_grace_time=settings.monitoring_misfire_grace_time,
        next_run_time=datetime.now(UTC),
        replace_existing=True,
    )

    return scheduler
