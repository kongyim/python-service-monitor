import asyncio
import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.application.coordinator import (
    MonitoringCoordinator,
)
from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.background.jobs import run_monitoring_job
from service_monitor.logging_context import (
    get_correlation_id,
    get_request_id,
    get_trigger,
    logging_context,
)
from service_monitor.logging_filters import ContextFilter
from service_monitor.models import (
    CheckRun,
    MonitoringExecution,
)


@pytest.fixture
def contextual_caplog(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    context_filter = ContextFilter()

    caplog.handler.addFilter(context_filter)

    caplog.set_level(
        logging.INFO,
        logger="service_monitor.background.jobs",
    )

    try:
        yield caplog

    finally:
        caplog.handler.removeFilter(context_filter)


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


def get_job_events(
    caplog: pytest.LogCaptureFixture,
) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if (
            record.name == "service_monitor.background.jobs"
            and hasattr(record, "event")
        )
    ]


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


async def test_scheduled_job_establishes_context(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
) -> None:
    execution = monitoring_service.run.return_value

    async def inspect_context(
        *,
        max_concurrency: int,
    ) -> MonitoringExecution:
        assert max_concurrency == 3

        assert get_request_id() is None
        assert get_trigger() == "scheduled"

        correlation_id = get_correlation_id()

        assert correlation_id is not None
        assert UUID(correlation_id).version == 4
        assert correlation_id != "outer-correlation"

        return execution

    monitoring_service.run.side_effect = inspect_context

    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="manual",
    ):
        async with httpx.AsyncClient() as http_client:
            with patch(
                "service_monitor.background.jobs.MonitoringService",
                return_value=monitoring_service,
            ):
                result = await run_monitoring_job(
                    session_factory=session_factory,
                    http_client=http_client,
                    coordinator=coordinator,
                    max_concurrency=3,
                )

        assert result is execution

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "manual"

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_scheduled_jobs_generate_unique_correlation_ids(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
) -> None:
    execution = monitoring_service.run.return_value

    correlation_ids: list[str] = []

    async def capture_context(
        *,
        max_concurrency: int,
    ) -> MonitoringExecution:
        assert max_concurrency == 5

        correlation_id = get_correlation_id()

        assert correlation_id is not None
        assert get_request_id() is None
        assert get_trigger() == "scheduled"

        correlation_ids.append(correlation_id)

        return execution

    monitoring_service.run.side_effect = capture_context

    async with httpx.AsyncClient() as http_client:
        with patch(
            "service_monitor.background.jobs.MonitoringService",
            return_value=monitoring_service,
        ):
            for _ in range(2):
                result = await run_monitoring_job(
                    session_factory=session_factory,
                    http_client=http_client,
                    coordinator=coordinator,
                )

                assert result is execution

                assert get_correlation_id() is None

    assert len(correlation_ids) == 2

    assert all(UUID(value).version == 4 for value in correlation_ids)

    assert correlation_ids[0] != correlation_ids[1]

    assert monitoring_service.run.await_count == 2


@pytest.mark.parametrize(
    "error",
    [
        MonitoringBusyError("A monitoring run is already in progress"),
        MonitoringShuttingDownError("Monitoring is shutting down"),
    ],
)
async def test_scheduled_rejection_contains_context(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
    contextual_caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="manual",
    ):
        async with httpx.AsyncClient() as http_client:
            with (
                patch(
                    "service_monitor.background.jobs.MonitoringService",
                    return_value=monitoring_service,
                ),
                patch.object(
                    coordinator,
                    "run",
                    new_callable=AsyncMock,
                ) as mock_run,
            ):
                mock_run.side_effect = error

                result = await run_monitoring_job(
                    session_factory=session_factory,
                    http_client=http_client,
                    coordinator=coordinator,
                )

        assert result is None

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "manual"

    records = get_job_events(contextual_caplog)

    assert len(records) == 1

    record = records[0]
    fields = vars(record)

    assert fields["event"] == "monitoring.skipped"
    assert fields["trigger"] == "scheduled"

    assert UUID(fields["correlation_id"]).version == 4

    assert fields["correlation_id"] != "outer-correlation"

    assert "request_id" not in fields

    assert record.levelno == logging.INFO
    assert record.exc_info is None

    monitoring_service.run.assert_not_awaited()

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_scheduled_failure_contains_context(
    coordinator: MonitoringCoordinator,
    session_factory: MagicMock,
    monitoring_service: AsyncMock,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    monitoring_service.run.side_effect = RuntimeError("Database connection failed")

    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="manual",
    ):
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

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "manual"

    records = get_job_events(contextual_caplog)

    assert len(records) == 1

    failed = records[0]
    fields = vars(failed)

    assert fields["event"] == "monitoring.failed"
    assert fields["trigger"] == "scheduled"

    assert UUID(fields["correlation_id"]).version == 4

    assert fields["correlation_id"] != "outer-correlation"

    assert "request_id" not in fields

    assert failed.levelno == logging.ERROR
    assert failed.exc_info is not None
    assert failed.exc_info[0] is RuntimeError

    assert not coordinator.is_running

    session_factory.return_value.__aexit__.assert_awaited_once()

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None
