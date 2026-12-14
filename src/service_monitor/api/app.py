from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from service_monitor.api.routers import (
    checks,
    health,
    services,
)
from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.settings import get_settings

app = FastAPI(
    title="Service Monitor API",
    description="Website and API monitoring platform",
    version="0.1.0",
)


@asynccontextmanager
async def lifespan(
    app: FastAPI,
) -> AsyncGenerator[None]:
    engine = create_db_engine(
        get_settings().database_url,
        echo=True,
    )
    app.state.session_factory = create_session_factory(engine)
    try:
        async with httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
        ) as client:
            app.state.http_client = client
            yield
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
