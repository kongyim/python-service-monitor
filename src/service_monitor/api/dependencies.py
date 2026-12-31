from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.application.analytics import AnalyticsService
from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.application.monitoring import (
    MonitoringService,
)
from service_monitor.checker import HttpServiceChecker
from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.notifications.factory import create_notifier
from service_monitor.protocols import (
    AnalyticsRepository,
    CheckRepository,
    ServiceChecker,
    ServiceRepository,
)
from service_monitor.repositories.analytics import (
    SqlAlchemyAnalyticsRepository,
)
from service_monitor.repositories.checks import (
    SqlAlchemyCheckRepository,
)
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


def get_http_client(
    request: Request,
) -> httpx.AsyncClient:
    client: httpx.AsyncClient = request.app.state.http_client
    return client


HttpClientDep = Annotated[
    httpx.AsyncClient,
    Depends(get_http_client),
]


def get_checker(
    client: HttpClientDep,
) -> ServiceChecker:
    return HttpServiceChecker(client)


CheckerDep = Annotated[
    ServiceChecker,
    Depends(get_checker),
]


async def get_db_session(
    request: Request,
) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )

    async with session_factory() as session:
        yield session


SessionDep = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


def get_service_repository(
    session: SessionDep,
) -> ServiceRepository:
    return SqlAlchemyServiceRepository(session)


ServiceRepositoryDep = Annotated[
    ServiceRepository,
    Depends(get_service_repository),
]


def get_check_repository(
    session: SessionDep,
) -> CheckRepository:
    return SqlAlchemyCheckRepository(session)


CheckRepositoryDep = Annotated[
    CheckRepository,
    Depends(get_check_repository),
]


def get_notifier(
    client: HttpClientDep,
) -> DiscordNotifier | None:
    return create_notifier(
        client=client,
        settings=get_settings(),
    )


NotifierDep = Annotated[
    DiscordNotifier | None,
    Depends(get_notifier),
]


def get_monitoring_service(
    checker: CheckerDep,
    service_repository: ServiceRepositoryDep,
    check_repository: CheckRepositoryDep,
    session: SessionDep,
    notifier: NotifierDep,
) -> MonitoringService:
    return MonitoringService(
        checker=checker,
        service_repository=service_repository,
        check_repository=check_repository,
        session=session,
        notifier=notifier,
    )


MonitoringServiceDep = Annotated[
    MonitoringService,
    Depends(get_monitoring_service),
]


def get_monitoring_coordinator(
    request: Request,
) -> MonitoringCoordinator:
    return request.app.state.monitoring_coordinator


MonitoringCoordinatorDep = Annotated[
    MonitoringCoordinator,
    Depends(get_monitoring_coordinator),
]


def get_analytics_repository(
    session: SessionDep,
) -> AnalyticsRepository:
    return SqlAlchemyAnalyticsRepository(session)


AnalyticsRepositoryDep = Annotated[
    AnalyticsRepository,
    Depends(get_analytics_repository),
]


def get_analytics_service(
    repository: AnalyticsRepositoryDep,
    session: SessionDep,
) -> AnalyticsService:
    return AnalyticsService(
        repository=repository,
        session=session,
    )


AnalyticsServiceDep = Annotated[
    AnalyticsService,
    Depends(get_analytics_service),
]
