import logging
from contextlib import asynccontextmanager

import httpx

# APScheduler 3.x does not ship type stubs.
from apscheduler.schedulers.asyncio import (  # pyright: ignore[reportMissingTypeStubs]
    AsyncIOScheduler,
)
from fastapi import FastAPI

from service_monitor.api.middleware import RequestContextMiddleware
from service_monitor.api.routers import (
    analytics,
    checks,
    health,
    services,
)
from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.background.scheduler import create_scheduler
from service_monitor.background.shutdown import shutdown_monitoring
from service_monitor.background.tracker import ScheduledJobTracker
from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.settings import get_settings

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Service Monitor API",
    description="Website and API monitoring platform",
    version="0.1.0",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    engine = create_db_engine(settings.database_url)

    scheduler: AsyncIOScheduler | None = None

    try:
        session_factory = create_session_factory(engine)

        app.state.session_factory = session_factory

        coordinator = MonitoringCoordinator()
        tracker = ScheduledJobTracker()

        app.state.monitoring_coordinator = coordinator
        app.state.scheduled_job_tracker = tracker

        async with httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
        ) as http_client:
            app.state.http_client = http_client

            try:
                if settings.monitoring_enabled:
                    scheduler = create_scheduler(
                        session_factory=session_factory,
                        http_client=http_client,
                        settings=settings,
                        coordinator=coordinator,
                        tracker=tracker,
                    )

                    scheduler.start()

                    logger.info("Monitoring scheduler started")

                app.state.scheduler = scheduler

                yield

            finally:
                await shutdown_monitoring(
                    scheduler=scheduler,
                    coordinator=coordinator,
                    tracker=tracker,
                    timeout_seconds=(settings.monitoring_shutdown_timeout_seconds),
                )

    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Service Monitor API",
        description="Website and API monitoring platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(RequestContextMiddleware)

    app.include_router(health.router)
    app.include_router(services.router)
    app.include_router(checks.router)
    app.include_router(analytics.router)
    return app


app = create_app()
