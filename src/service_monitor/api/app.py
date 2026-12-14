import asyncio
import logging
from contextlib import asynccontextmanager
from functools import partial

import httpx
from fastapi import FastAPI

from service_monitor.api.routers import (
    checks,
    health,
    services,
)
from service_monitor.background.jobs import (
    run_monitoring_job,
)
from service_monitor.background.worker import (
    run_periodic_job,
    stop_background_task,
)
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

    engine = create_db_engine(
        settings.database_url,
    )

    background_task: asyncio.Task[None] | None = None

    try:
        session_factory = create_session_factory(
            engine,
        )

        app.state.session_factory = session_factory

        async with httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
        ) as http_client:
            app.state.http_client = http_client

            try:
                if settings.monitoring_enabled:
                    job = partial(
                        run_monitoring_job,
                        session_factory,
                        http_client,
                        max_concurrency=(settings.monitoring_max_concurrency),
                    )

                    background_task = asyncio.create_task(
                        run_periodic_job(
                            job,
                            interval_seconds=(settings.monitoring_interval_seconds),
                        ),
                        name="monitoring-worker",
                    )

                    logger.info("Background monitoring started")

                app.state.monitoring_task = background_task

                yield

            finally:
                if background_task is not None:
                    await stop_background_task(
                        background_task,
                    )

                    logger.info("Background monitoring stopped")

    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Service Monitor API",
        description="Website and API monitoring platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.include_router(health.router)
    app.include_router(services.router)
    app.include_router(checks.router)
    return app


app = create_app()
