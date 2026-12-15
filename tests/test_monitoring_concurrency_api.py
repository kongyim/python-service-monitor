import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.api.dependencies import (
    get_monitoring_service,
)
from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.background.jobs import run_monitoring_job
from service_monitor.models import (
    CheckRun,
    MonitoringExecution,
)


def create_execution() -> MonitoringExecution:
    now = datetime.now(UTC)

    return MonitoringExecution(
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


async def test_rejects_concurrent_monitoring_requests(
    app: FastAPI,
    api_client: httpx.AsyncClient,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    monitoring_service = AsyncMock(spec_set=MonitoringService)

    async def slow_run(
        *,
        max_concurrency: int,
    ) -> MonitoringExecution:
        started.set()

        await release.wait()

        return create_execution()

    monitoring_service.run.side_effect = slow_run

    app.dependency_overrides[get_monitoring_service] = lambda: monitoring_service

    first_request = asyncio.create_task(
        api_client.post(
            "/checks",
            json={"max_concurrency": 5},
        )
    )

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

        second_response = await asyncio.wait_for(
            api_client.post(
                "/checks",
                json={"max_concurrency": 5},
            ),
            timeout=2,
        )

        assert second_response.status_code == 409

        assert second_response.json() == {
            "detail": ("A monitoring run is already in progress")
        }

        monitoring_service.run.assert_awaited_once_with(
            max_concurrency=5,
        )

    finally:
        release.set()

        first_response = await asyncio.wait_for(
            first_request,
            timeout=2,
        )

        app.dependency_overrides.pop(
            get_monitoring_service,
            None,
        )

    assert first_response.status_code == 200

    assert first_response.json()["run_id"] == 999


async def test_accepts_request_after_previous_run(
    app: FastAPI,
    api_client: httpx.AsyncClient,
) -> None:
    monitoring_service = AsyncMock(spec_set=MonitoringService)

    monitoring_service.run.return_value = create_execution()

    app.dependency_overrides[get_monitoring_service] = lambda: monitoring_service

    try:
        first_response = await api_client.post(
            "/checks",
            json={"max_concurrency": 3},
        )

        second_response = await api_client.post(
            "/checks",
            json={"max_concurrency": 5},
        )

        assert first_response.status_code == 200
        assert second_response.status_code == 200

        assert monitoring_service.run.await_count == 2

    finally:
        app.dependency_overrides.pop(
            get_monitoring_service,
            None,
        )


async def test_manual_request_rejected_during_scheduled_job(
    app: FastAPI,
    api_client: httpx.AsyncClient,
) -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    coordinator = app.state.monitoring_coordinator

    scheduled_service = AsyncMock(spec_set=MonitoringService)

    manual_service = AsyncMock(spec_set=MonitoringService)

    manual_service.run.return_value = create_execution()

    async def slow_run(**kwargs: object) -> MonitoringExecution:
        started.set()
        await release.wait()

        return create_execution()

    scheduled_service.run.side_effect = slow_run

    session_factory = MagicMock(spec_set=async_sessionmaker)

    session = MagicMock(spec_set=AsyncSession)

    session_factory.return_value.__aenter__.return_value = session
    session_factory.return_value.__aexit__.return_value = False

    app.dependency_overrides[get_monitoring_service] = lambda: manual_service

    try:
        async with httpx.AsyncClient() as http_client:
            with patch(
                "service_monitor.background.jobs.MonitoringService",
                return_value=scheduled_service,
            ):
                scheduled_task = asyncio.create_task(
                    run_monitoring_job(
                        session_factory=session_factory,
                        http_client=http_client,
                        coordinator=coordinator,
                    )
                )

                try:
                    await asyncio.wait_for(
                        started.wait(),
                        timeout=2,
                    )

                    response = await asyncio.wait_for(
                        api_client.post(
                            "/checks",
                            json={"max_concurrency": 5},
                        ),
                        timeout=2,
                    )

                    assert response.status_code == 409

                    manual_service.run.assert_not_awaited()

                finally:
                    release.set()

                    result = await asyncio.wait_for(
                        scheduled_task,
                        timeout=2,
                    )

                assert result is not None

        assert not coordinator.is_running

        response = await api_client.post(
            "/checks",
            json={"max_concurrency": 5},
        )

        assert response.status_code == 200

        manual_service.run.assert_awaited_once_with(
            max_concurrency=5,
        )

    finally:
        app.dependency_overrides.pop(
            get_monitoring_service,
            None,
        )


async def test_manual_request_rejected_during_draining(
    app: FastAPI,
    api_client: httpx.AsyncClient,
) -> None:
    coordinator = app.state.monitoring_coordinator

    coordinator.begin_draining()

    monitoring_service = AsyncMock(
        spec_set=MonitoringService,
    )

    app.dependency_overrides[get_monitoring_service] = lambda: monitoring_service

    try:
        response = await api_client.post(
            "/checks",
            json={"max_concurrency": 5},
        )

        assert response.status_code == 503

        assert response.json() == {"detail": "Monitoring is shutting down"}

        monitoring_service.run.assert_not_awaited()

    finally:
        app.dependency_overrides.pop(
            get_monitoring_service,
            None,
        )
