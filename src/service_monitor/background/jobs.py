import logging

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
from service_monitor.application.monitoring import MonitoringService
from service_monitor.checker import HttpServiceChecker
from service_monitor.logging_context import (
    generate_correlation_id,
    logging_context,
)
from service_monitor.models import MonitoringExecution
from service_monitor.notifications.factory import create_notifier
from service_monitor.repositories.checks import SqlAlchemyCheckRepository
from service_monitor.repositories.services import SqlAlchemyServiceRepository
from service_monitor.settings import get_settings

logger = logging.getLogger(__name__)


async def run_monitoring_job(
    session_factory: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
    coordinator: MonitoringCoordinator,
    *,
    max_concurrency: int = 5,
) -> MonitoringExecution | None:
    with logging_context(
        request_id=None,
        correlation_id=generate_correlation_id(),
        trigger="scheduled",
    ):
        try:
            async with session_factory() as session:
                notifier = create_notifier(
                    client=http_client,
                    settings=get_settings(),
                )

                checker = HttpServiceChecker(http_client)

                service_repository = SqlAlchemyServiceRepository(session)

                check_repository = SqlAlchemyCheckRepository(session)

                monitoring_service = MonitoringService(
                    checker=checker,
                    service_repository=service_repository,
                    check_repository=check_repository,
                    session=session,
                    notifier=notifier,
                )

                return await coordinator.run(
                    monitoring_service,
                    max_concurrency=max_concurrency,
                )

        except MonitoringBusyError:
            logger.info(
                "Scheduled monitoring skipped: another monitoring run is in progress",
                extra={
                    "event": "monitoring.skipped",
                },
            )
            return None

        except MonitoringShuttingDownError:
            logger.info(
                "Scheduled monitoring skipped: monitoring is shutting down",
                extra={
                    "event": "monitoring.skipped",
                },
            )
            return None

        except Exception:
            logger.exception(
                "Scheduled monitoring failed",
                extra={
                    "event": "monitoring.failed",
                },
            )
            raise
