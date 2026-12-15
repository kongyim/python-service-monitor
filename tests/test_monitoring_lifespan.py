import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from asgi_lifespan import LifespanManager

from service_monitor.api.app import create_app
from service_monitor.settings import get_settings


async def test_lifespan_starts_and_stops_scheduler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test",
    )

    monkeypatch.setenv("MONITORING_ENABLED", "true")
    monkeypatch.setenv("MONITORING_INTERVAL_SECONDS", "60")
    monkeypatch.setenv(
        "MONITORING_SHUTDOWN_TIMEOUT_SECONDS",
        "2",
    )

    get_settings.cache_clear()

    started = asyncio.Event()
    cleaned_up = asyncio.Event()
    release = asyncio.Event()

    async def fake_job(**kwargs: object) -> None:
        started.set()

        try:
            await release.wait()
        finally:
            await asyncio.sleep(0)
            cleaned_up.set()

    try:
        app = create_app()

        with patch(
            "service_monitor.background.scheduler.run_monitoring_job",
            new_callable=AsyncMock,
        ) as job:
            job.side_effect = fake_job

            async with LifespanManager(app):
                scheduler = app.state.scheduler
                tracker = app.state.scheduled_job_tracker
                coordinator = app.state.monitoring_coordinator
                http_client = app.state.http_client

                try:
                    await asyncio.wait_for(
                        started.wait(),
                        timeout=2,
                    )

                    assert scheduler.running
                    assert tracker.active_count == 1
                    assert not http_client.is_closed

                finally:
                    release.set()

            assert not scheduler.running
            assert tracker.active_count == 0
            assert not tracker.is_accepting
            assert coordinator.is_draining

            assert cleaned_up.is_set()
            assert http_client.is_closed

            job.assert_awaited_once()

    finally:
        get_settings.cache_clear()
