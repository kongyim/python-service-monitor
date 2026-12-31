import logging
from datetime import UTC, datetime
from time import perf_counter

from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.models import (
    MonitoringExecution,
    ServiceCheckResult,
)
from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.protocols import (
    CheckRepository,
    ServiceChecker,
    ServiceRepository,
)
from service_monitor.runner import run_checks
from service_monitor.transitions import build_monitoring_events

logger = logging.getLogger(__name__)


class MonitoringService:
    def __init__(
        self,
        checker: ServiceChecker,
        service_repository: ServiceRepository,
        check_repository: CheckRepository,
        session: AsyncSession,
        notifier: DiscordNotifier | None = None,
    ) -> None:
        self._checker = checker
        self._service_repository = service_repository
        self._check_repository = check_repository
        self._session = session
        self._notifier = notifier

    async def run(
        self,
        *,
        max_concurrency: int = 5,
    ) -> MonitoringExecution:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")

        async with self._session.begin():
            services = await self._service_repository.get_all(active_only=True)

        configs = [service.to_config() for service in services]

        logger.info(
            "Monitoring started: total=%d",
            len(services),
            extra={
                "event": "monitoring.started",
                "total": len(services),
            },
        )

        started_at = datetime.now(UTC)
        start_time = perf_counter()

        results = await run_checks(
            self._checker,
            configs,
            max_concurrency=max_concurrency,
        )

        execution_time = perf_counter() - start_time
        completed_at = datetime.now(UTC)

        service_results = [
            ServiceCheckResult(
                service_id=service.id,
                result=result,
            )
            for service, result in zip(
                services,
                results,
                strict=True,
            )
        ]

        async with self._session.begin():
            previous_statuses = await self._check_repository.get_latest_statuses(
                [item.service_id for item in service_results]
            )

            run = await self._check_repository.create_run(
                started_at=started_at,
                completed_at=completed_at,
                results=service_results,
            )

            events = build_monitoring_events(
                run_id=run.id,
                occurred_at=completed_at,
                previous_statuses=previous_statuses,
                results=service_results,
            )

        duration_ms = round(
            execution_time * 1000,
            2,
        )

        logger.info(
            "Monitoring completed: run_id=%d total=%d up=%d down=%d duration_ms=%.2f",
            run.id,
            run.total,
            run.up,
            run.down,
            duration_ms,
            extra={
                "event": "monitoring.completed",
                "run_id": run.id,
                "total": run.total,
                "up": run.up,
                "down": run.down,
                "duration_ms": duration_ms,
            },
        )

        for event in events:
            logger.info(
                "%s: %s (%s -> %s)",
                event.event_type,
                event.service_name,
                event.previous_status,
                event.current_status,
                extra={
                    "event": "monitoring.status_changed",
                    "event_id": str(event.event_id),
                    "event_type": event.event_type.value,
                    "run_id": event.run_id,
                    "service_id": event.service_id,
                    "service_name": event.service_name,
                    "previous_status": event.previous_status,
                    "current_status": event.current_status,
                    "status_code": event.status_code,
                    "duration_ms": event.response_time,
                },
            )

        if self._notifier is not None:
            for event in events:
                await self._notifier.send(event)

        return MonitoringExecution(
            run=run,
            results=results,
            execution_time=execution_time,
            events=events,
        )
