import httpx
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.checker import HttpServiceChecker
from service_monitor.models import MonitoringExecution
from service_monitor.repositories.checks import (
    SqlAlchemyCheckRepository,
)
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)


async def run_monitoring_job(
    session_factory: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
    *,
    max_concurrency: int = 5,
) -> MonitoringExecution:
    async with session_factory() as session:
        checker = HttpServiceChecker(http_client)

        service_repository = SqlAlchemyServiceRepository(session)

        check_repository = SqlAlchemyCheckRepository(session)

        monitoring_service = MonitoringService(
            checker=checker,
            service_repository=service_repository,
            check_repository=check_repository,
            session=session,
        )

        return await monitoring_service.run(
            max_concurrency=max_concurrency,
        )
