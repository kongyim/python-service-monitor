import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.events import MonitoringEventType
from service_monitor.models import (
    CheckResult,
    CheckRun,
    Service,
    ServiceCheckResult,
    ServiceConfig,
    ServiceStatus,
)
from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.protocols import (
    CheckRepository,
    ServiceChecker,
    ServiceRepository,
)

BASE_TIME = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)

MONITORING_LOGGER = "service_monitor.application.monitoring"


def get_monitoring_events(
    caplog: pytest.LogCaptureFixture,
) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.name == MONITORING_LOGGER and hasattr(record, "event")
    ]


def make_service(
    service_id: int,
    name: str,
    url: str,
) -> Service:
    return Service(
        id=service_id,
        name=name,
        url=url,
        is_active=True,
        created_at=BASE_TIME,
        updated_at=BASE_TIME,
    )


def make_check_result(
    service: ServiceConfig,
    status_code: int | None = 200,
    response_time: float = 100.0,
    error: str | None = None,
) -> CheckResult:
    return CheckResult(
        name=service.name,
        url=service.url,
        status_code=status_code,
        response_time=response_time,
        error=error,
    )


@dataclass(slots=True)
class MonitoringMocks:
    checker: AsyncMock
    service_repository: AsyncMock
    check_repository: AsyncMock
    session: MagicMock


@pytest.fixture
def mocks() -> MonitoringMocks:
    checker = AsyncMock(
        spec_set=ServiceChecker,
    )

    service_repository = AsyncMock(
        spec_set=ServiceRepository,
    )

    check_repository = AsyncMock(
        spec_set=CheckRepository,
    )

    check_repository.get_latest_statuses.return_value = {}

    session = MagicMock(
        spec_set=AsyncSession,
    )

    session.begin.return_value.__aenter__.return_value = None
    session.begin.return_value.__aexit__.return_value = False

    return MonitoringMocks(
        checker=checker,
        service_repository=service_repository,
        check_repository=check_repository,
        session=session,
    )


@pytest.fixture
def monitoring_service(
    mocks: MonitoringMocks,
) -> MonitoringService:
    return MonitoringService(
        checker=mocks.checker,
        service_repository=mocks.service_repository,
        check_repository=mocks.check_repository,
        session=mocks.session,
    )


@pytest.fixture
def services() -> list[Service]:
    return [
        make_service(
            101,
            "Google",
            "https://google.com",
        ),
        make_service(
            205,
            "GitHub",
            "https://github.com",
        ),
    ]


@pytest.fixture
def configured_mocks(
    mocks: MonitoringMocks,
    services: list[Service],
) -> MonitoringMocks:
    mocks.service_repository.get_all.return_value = services

    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        return make_check_result(service)

    mocks.checker.check.side_effect = check

    async def create_run(
        *,
        started_at: datetime,
        completed_at: datetime,
        results: list[ServiceCheckResult],
    ) -> CheckRun:
        total = len(results)

        up = sum(1 for item in results if item.result.is_healthy)

        return CheckRun(
            id=999,
            started_at=started_at,
            completed_at=completed_at,
            total=total,
            up=up,
            down=total - up,
        )

    mocks.check_repository.create_run.side_effect = create_run

    return mocks


async def test_successful_monitoring_execution(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    execution = await monitoring_service.run()

    assert execution.run.id == 999
    assert execution.run.total == 2
    assert execution.run.up == 2
    assert execution.run.down == 0

    assert len(execution.results) == 2

    assert all(result.is_healthy for result in execution.results)

    assert execution.execution_time >= 0

    assert execution.run.completed_at >= execution.run.started_at


async def test_loads_active_services_only(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    await monitoring_service.run()

    configured_mocks.service_repository.get_all.assert_awaited_once_with(
        active_only=True,
    )


async def test_checks_every_service(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    services: list[Service],
) -> None:
    await monitoring_service.run()

    checker = configured_mocks.checker.check

    assert checker.await_count == 2

    for service in services:
        checker.assert_any_await(
            service.to_config(),
        )


async def test_mixed_monitoring_results(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        if service.name == "Google":
            return make_check_result(
                service,
                status_code=200,
            )

        return make_check_result(
            service,
            status_code=503,
        )

    configured_mocks.checker.check.side_effect = check

    execution = await monitoring_service.run()

    assert execution.run.total == 2
    assert execution.run.up == 1
    assert execution.run.down == 1

    assert execution.results[0].is_healthy
    assert not execution.results[1].is_healthy


async def test_timeout_result_is_preserved(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        return make_check_result(
            service,
            status_code=None,
            response_time=5000.0,
            error="Request timed out",
        )

    configured_mocks.checker.check.side_effect = check

    execution = await monitoring_service.run()

    assert execution.run.total == 2
    assert execution.run.up == 0
    assert execution.run.down == 2

    for result in execution.results:
        assert result.status_code is None
        assert result.error == "Request timed out"
        assert result.response_time == 5000.0


async def test_results_are_mapped_to_service_ids(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    await monitoring_service.run()

    create_run = configured_mocks.check_repository.create_run

    create_run.assert_awaited_once()

    assert create_run.await_args is not None

    saved_results = create_run.await_args.kwargs["results"]

    assert len(saved_results) == 2

    assert saved_results[0].service_id == 101
    assert saved_results[0].result.name == "Google"

    assert saved_results[1].service_id == 205
    assert saved_results[1].result.name == "GitHub"


async def test_no_active_services(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    configured_mocks.service_repository.get_all.return_value = []

    execution = await monitoring_service.run()

    assert execution.run.total == 0
    assert execution.run.up == 0
    assert execution.run.down == 0

    assert execution.results == []

    configured_mocks.checker.check.assert_not_awaited()

    create_run = configured_mocks.check_repository.create_run

    create_run.assert_awaited_once()

    assert create_run.await_args is not None
    assert create_run.await_args.kwargs["results"] == []


@pytest.mark.parametrize(
    "max_concurrency",
    [0, -1, -10],
)
async def test_invalid_concurrency(
    monitoring_service: MonitoringService,
    mocks: MonitoringMocks,
    max_concurrency: int,
) -> None:
    with pytest.raises(
        ValueError,
        match="max_concurrency must be at least 1",
    ):
        await monitoring_service.run(
            max_concurrency=max_concurrency,
        )

    mocks.session.begin.assert_not_called()

    mocks.service_repository.get_all.assert_not_awaited()

    mocks.checker.check.assert_not_awaited()

    mocks.check_repository.create_run.assert_not_awaited()


async def test_forwards_concurrency_to_runner(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    monkeypatch: pytest.MonkeyPatch,
    services: list[Service],
) -> None:
    runner = AsyncMock(
        return_value=[make_check_result(service.to_config()) for service in services],
    )

    monkeypatch.setattr(
        "service_monitor.application.monitoring.run_checks",
        runner,
    )

    await monitoring_service.run(
        max_concurrency=3,
    )

    runner.assert_awaited_once_with(
        configured_mocks.checker,
        [service.to_config() for service in services],
        max_concurrency=3,
    )


async def test_uses_two_transactions(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    await monitoring_service.run()

    session = configured_mocks.session

    assert session.begin.call_count == 2

    transaction = session.begin.return_value

    assert transaction.__aenter__.await_count == 2
    assert transaction.__aexit__.await_count == 2


async def test_transaction_boundaries(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    services: list[Service],
) -> None:
    events: list[str] = []

    transaction_active = False

    @asynccontextmanager
    async def transaction() -> AsyncGenerator[None]:
        nonlocal transaction_active

        assert not transaction_active

        transaction_active = True
        events.append("BEGIN")

        try:
            yield
        finally:
            transaction_active = False
            events.append("END")

    async def get_all(
        *,
        active_only: bool = True,
    ) -> list[Service]:
        assert transaction_active
        assert active_only

        events.append("LOAD_SERVICES")

        return services

    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        assert not transaction_active

        events.append("HTTP_CHECK")

        return make_check_result(service)

    async def create_run(
        *,
        started_at: datetime,
        completed_at: datetime,
        results: list[ServiceCheckResult],
    ) -> CheckRun:
        assert transaction_active

        events.append("SAVE_RESULTS")

        return CheckRun(
            id=999,
            started_at=started_at,
            completed_at=completed_at,
            total=len(results),
            up=len(results),
            down=0,
        )

    async def get_latest_statuses(
        service_ids: list[int],
    ) -> dict[int, ServiceStatus]:
        assert transaction_active
        assert service_ids == [101, 205]

        events.append("LOAD_PREVIOUS_STATUSES")

        return {}

    configured_mocks.session.begin.side_effect = transaction

    configured_mocks.service_repository.get_all.side_effect = get_all

    configured_mocks.checker.check.side_effect = check

    configured_mocks.check_repository.create_run.side_effect = create_run

    configured_mocks.check_repository.get_latest_statuses.side_effect = (
        get_latest_statuses
    )

    await monitoring_service.run()

    assert events == [
        "BEGIN",
        "LOAD_SERVICES",
        "END",
        "HTTP_CHECK",
        "HTTP_CHECK",
        "BEGIN",
        "LOAD_PREVIOUS_STATUSES",
        "SAVE_RESULTS",
        "END",
    ]

    assert not transaction_active


async def test_repository_read_failure(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    configured_mocks.service_repository.get_all.side_effect = RuntimeError(
        "Database unavailable"
    )

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        await monitoring_service.run()

    configured_mocks.checker.check.assert_not_awaited()

    configured_mocks.check_repository.create_run.assert_not_awaited()

    assert configured_mocks.session.begin.call_count == 1


async def test_unexpected_checker_failure(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    configured_mocks.service_repository.get_all.return_value = [
        make_service(
            101,
            "Google",
            "https://google.com",
        ),
    ]

    configured_mocks.checker.check.side_effect = RuntimeError(
        "Unexpected checker error"
    )

    with pytest.raises(ExceptionGroup) as exc_info:
        await monitoring_service.run()

    assert any(
        isinstance(error, RuntimeError) and str(error) == "Unexpected checker error"
        for error in exc_info.value.exceptions
    )

    configured_mocks.check_repository.create_run.assert_not_awaited()

    assert configured_mocks.session.begin.call_count == 1


async def test_persistence_failure(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    configured_mocks.check_repository.create_run.side_effect = RuntimeError(
        "Unable to save monitoring results"
    )

    with pytest.raises(
        RuntimeError,
        match="Unable to save monitoring results",
    ):
        await monitoring_service.run()

    assert configured_mocks.checker.check.await_count == 2

    configured_mocks.check_repository.create_run.assert_awaited_once()

    assert configured_mocks.session.begin.call_count == 2

    transaction = configured_mocks.session.begin.return_value

    assert transaction.__aexit__.await_count == 2

    exit_args = transaction.__aexit__.await_args

    assert exit_args is not None
    assert exit_args.args[0] is RuntimeError


async def test_successful_monitoring_events(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(
        logging.INFO,
        logger=MONITORING_LOGGER,
    ):
        await monitoring_service.run()

    records = get_monitoring_events(caplog)

    events = [record.__dict__["event"] for record in records]

    assert events == [
        "monitoring.started",
        "monitoring.completed",
    ]

    assert all(record.levelno == logging.INFO for record in records)


async def test_structured_monitoring_event_fields(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        return make_check_result(
            service,
            status_code=(200 if service.name == "Google" else 503),
        )

    configured_mocks.checker.check.side_effect = check

    with caplog.at_level(
        logging.INFO,
        logger=MONITORING_LOGGER,
    ):
        execution = await monitoring_service.run()

    started, completed, status_changed = get_monitoring_events(caplog)

    assert vars(status_changed)["event"] == "monitoring.status_changed"
    assert vars(status_changed)["event_type"] == "INITIAL_FAILURE"
    assert vars(status_changed)["service_id"] == 205
    assert vars(status_changed)["previous_status"] is None
    assert vars(status_changed)["current_status"] == ServiceStatus.DOWN

    assert started.__dict__["event"] == ("monitoring.started")
    assert started.__dict__["total"] == 2
    assert not hasattr(started, "run_id")

    assert completed.__dict__["event"] == ("monitoring.completed")
    assert completed.__dict__["run_id"] == 999
    assert completed.__dict__["total"] == 2
    assert completed.__dict__["up"] == 1
    assert completed.__dict__["down"] == 1

    duration_ms = completed.__dict__["duration_ms"]

    assert isinstance(duration_ms, float)
    assert duration_ms >= 0

    assert duration_ms == round(
        execution.execution_time * 1000,
        2,
    )


async def test_checker_failure_does_not_log_completed(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    caplog: pytest.LogCaptureFixture,
) -> None:
    configured_mocks.service_repository.get_all.return_value = [
        make_service(
            101,
            "Google",
            "https://google.com",
        ),
    ]

    configured_mocks.checker.check.side_effect = RuntimeError(
        "Unexpected checker error"
    )

    with caplog.at_level(
        logging.INFO,
        logger=MONITORING_LOGGER,
    ):
        with pytest.raises(ExceptionGroup):
            await monitoring_service.run()

    events = [record.__dict__["event"] for record in get_monitoring_events(caplog)]

    assert "monitoring.started" in events
    assert "monitoring.completed" not in events

    configured_mocks.check_repository.create_run.assert_not_awaited()


async def test_persistence_failure_does_not_log_completed(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    caplog: pytest.LogCaptureFixture,
) -> None:
    configured_mocks.check_repository.create_run.side_effect = RuntimeError(
        "Unable to save monitoring results"
    )

    with caplog.at_level(
        logging.INFO,
        logger=MONITORING_LOGGER,
    ):
        with pytest.raises(
            RuntimeError,
            match="Unable to save monitoring results",
        ):
            await monitoring_service.run()

    events = [record.__dict__["event"] for record in get_monitoring_events(caplog)]

    assert "monitoring.started" in events
    assert "monitoring.completed" not in events

    configured_mocks.check_repository.create_run.assert_awaited_once()


async def test_commit_failure_does_not_log_completed(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
    caplog: pytest.LogCaptureFixture,
) -> None:
    transaction = configured_mocks.session.begin.return_value

    transaction.__aexit__.side_effect = [
        False,
        RuntimeError("Commit failed"),
    ]

    with caplog.at_level(
        logging.INFO,
        logger=MONITORING_LOGGER,
    ):
        with pytest.raises(
            RuntimeError,
            match="Commit failed",
        ):
            await monitoring_service.run()

    events = [record.__dict__["event"] for record in get_monitoring_events(caplog)]

    assert "monitoring.started" in events
    assert "monitoring.completed" not in events

    configured_mocks.check_repository.create_run.assert_awaited_once()

    assert configured_mocks.session.begin.call_count == 2
    assert transaction.__aexit__.await_count == 2

    transaction.__aexit__.assert_awaited_with(
        None,
        None,
        None,
    )


async def test_monitoring_status_changes(
    monitoring_service: MonitoringService,
    configured_mocks: MonitoringMocks,
) -> None:
    configured_mocks.check_repository.get_latest_statuses.return_value = {
        101: ServiceStatus.DOWN,
        205: ServiceStatus.UP,
    }

    async def check(
        service: ServiceConfig,
    ) -> CheckResult:
        return make_check_result(
            service,
            status_code=(200 if service.name == "Google" else 503),
        )

    configured_mocks.checker.check.side_effect = check

    execution = await monitoring_service.run()

    assert len(execution.events) == 2

    recovered, failed = execution.events

    assert recovered.service_id == 101
    assert recovered.event_type is (MonitoringEventType.SERVICE_RECOVERED)

    assert failed.service_id == 205
    assert failed.event_type is (MonitoringEventType.SERVICE_DOWN)

    assert all(event.run_id == execution.run.id for event in execution.events)

    configured_mocks.check_repository.get_latest_statuses.assert_awaited_once_with(
        [101, 205]
    )


async def test_send_notifications_on_status_change(
    configured_mocks: MonitoringMocks,
) -> None:
    notifier = AsyncMock(spec_set=DiscordNotifier)
    notifier.send.return_value = True

    configured_mocks.check_repository.get_latest_statuses.return_value = {
        101: ServiceStatus.DOWN,
        205: ServiceStatus.UP,
    }

    async def check(service: ServiceConfig) -> CheckResult:
        return make_check_result(
            service,
            status_code=(200 if service.name == "Google" else 503),
        )

    configured_mocks.checker.check.side_effect = check

    service = MonitoringService(
        checker=configured_mocks.checker,
        service_repository=configured_mocks.service_repository,
        check_repository=configured_mocks.check_repository,
        session=configured_mocks.session,
        notifier=notifier,
    )

    execution = await service.run()

    assert len(execution.events) == 2
    assert notifier.send.await_count == 2

    for event in execution.events:
        notifier.send.assert_any_await(event)


async def test_no_notification_when_status_unchanged(
    configured_mocks: MonitoringMocks,
) -> None:
    notifier = AsyncMock(spec_set=DiscordNotifier)

    configured_mocks.check_repository.get_latest_statuses.return_value = {
        101: ServiceStatus.UP,
        205: ServiceStatus.UP,
    }

    async def check(service: ServiceConfig) -> CheckResult:
        return make_check_result(
            service,
            status_code=200,
        )

    configured_mocks.checker.check.side_effect = check

    service = MonitoringService(
        checker=configured_mocks.checker,
        service_repository=configured_mocks.service_repository,
        check_repository=configured_mocks.check_repository,
        session=configured_mocks.session,
        notifier=notifier,
    )

    execution = await service.run()

    assert execution.events == []
    notifier.send.assert_not_awaited()


@pytest.mark.parametrize("failure_stage", ["flush", "commit"])
async def test_persistence_failure_never_sends_notifications(
    configured_mocks: MonitoringMocks,
    failure_stage: str,
) -> None:
    notifier = AsyncMock(spec_set=DiscordNotifier)
    configured_mocks.check_repository.get_latest_statuses.return_value = {
        101: ServiceStatus.DOWN,
        205: ServiceStatus.DOWN,
    }
    error = RuntimeError("Persistence failed")
    if failure_stage == "flush":
        configured_mocks.check_repository.create_run.side_effect = error
    else:
        configured_mocks.session.begin.return_value.__aexit__.side_effect = [
            False,
            error,
        ]

    service = MonitoringService(
        checker=configured_mocks.checker,
        service_repository=configured_mocks.service_repository,
        check_repository=configured_mocks.check_repository,
        session=configured_mocks.session,
        notifier=notifier,
    )
    with pytest.raises(RuntimeError, match="Persistence failed"):
        await service.run()
    configured_mocks.check_repository.create_run.assert_awaited_once()
    notifier.send.assert_not_awaited()


async def test_notification_failure_does_not_fail_monitoring(
    configured_mocks: MonitoringMocks,
) -> None:
    notifier = AsyncMock(spec_set=DiscordNotifier)
    notifier.send.return_value = False

    configured_mocks.check_repository.get_latest_statuses.return_value = {
        101: ServiceStatus.UP,
        205: ServiceStatus.UP,
    }

    async def check(service: ServiceConfig) -> CheckResult:
        return make_check_result(
            service,
            status_code=503,
        )

    configured_mocks.checker.check.side_effect = check

    service = MonitoringService(
        checker=configured_mocks.checker,
        service_repository=configured_mocks.service_repository,
        check_repository=configured_mocks.check_repository,
        session=configured_mocks.session,
        notifier=notifier,
    )

    execution = await service.run()

    assert execution.run.total == 2
    assert execution.run.down == 2
    assert len(execution.events) == 2
    assert notifier.send.await_count == 2

    configured_mocks.check_repository.create_run.assert_awaited_once()
