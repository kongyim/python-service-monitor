from typing import Protocol, cast
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from sqlalchemy.ext.asyncio import async_sessionmaker

from service_monitor.application.coordinator import (
    MonitoringCoordinator,
)
from service_monitor.background.scheduler import (
    MONITORING_JOB_ID,
    create_scheduler,
    tracked_monitoring_job,
)
from service_monitor.background.tracker import ScheduledJobTracker
from service_monitor.settings import Settings


class ScheduledJob(Protocol):
    """Job fields inspected here; APScheduler 3.x provides no type stubs."""

    func: object
    max_instances: int
    coalesce: bool
    misfire_grace_time: int | None
    kwargs: dict[str, object]


async def test_tracked_monitoring_job_executes() -> None:
    tracker = ScheduledJobTracker()
    coordinator = MonitoringCoordinator()

    session_factory = MagicMock(
        spec=async_sessionmaker,
    )

    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.scheduler.run_monitoring_job",
            new_callable=AsyncMock,
        ) as job:
            result = await tracked_monitoring_job(
                session_factory=session_factory,
                http_client=http_client,
                coordinator=coordinator,
                tracker=tracker,
                max_concurrency=3,
            )

            job.assert_awaited_once_with(
                session_factory=session_factory,
                http_client=http_client,
                coordinator=coordinator,
                max_concurrency=3,
            )

            assert result is job.return_value

    assert tracker.active_count == 0


async def test_tracked_monitoring_job_rejects_new_work() -> None:
    tracker = ScheduledJobTracker()
    coordinator = MonitoringCoordinator()

    tracker.stop_accepting()

    session_factory = MagicMock(
        spec=async_sessionmaker,
    )

    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.scheduler.run_monitoring_job",
            new_callable=AsyncMock,
        ) as job:
            result = await tracked_monitoring_job(
                session_factory=session_factory,
                http_client=http_client,
                coordinator=coordinator,
                tracker=tracker,
            )

            job.assert_not_awaited()

    assert result is None
    assert tracker.active_count == 0

    session_factory.assert_not_called()


async def test_create_scheduler_configuration() -> None:
    tracker = ScheduledJobTracker()
    coordinator = MonitoringCoordinator()

    session_factory = MagicMock(
        spec=async_sessionmaker,
    )

    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        monitoring_interval_seconds=15,
        monitoring_max_concurrency=3,
        monitoring_misfire_grace_time=20,
    )

    async with httpx.AsyncClient() as http_client:
        scheduler = create_scheduler(
            session_factory=session_factory,
            http_client=http_client,
            settings=settings,
            coordinator=coordinator,
            tracker=tracker,
        )

        job = cast(
            ScheduledJob | None,
            scheduler.get_job(MONITORING_JOB_ID),  # pyright: ignore[reportUnknownMemberType]
        )

        assert job is not None
        assert job.func is tracked_monitoring_job
        assert job.max_instances == 1
        assert job.coalesce is True
        assert job.misfire_grace_time == 20

        assert job.kwargs["tracker"] is tracker
        assert job.kwargs["coordinator"] is coordinator
        assert job.kwargs["http_client"] is http_client
        assert job.kwargs["session_factory"] is session_factory
        assert job.kwargs["max_concurrency"] == 3

        assert not scheduler.running
