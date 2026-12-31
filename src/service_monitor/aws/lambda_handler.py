import asyncio

import httpx

from service_monitor.application.coordinator import MonitoringCoordinator
from service_monitor.background.jobs import run_monitoring_job
from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.logging_config import configure_logging
from service_monitor.settings import Settings, get_settings


async def run_scheduled_monitoring(
    settings: Settings,
) -> dict[str, str | int]:
    engine = create_db_engine(
        settings.database_url,
    )

    try:
        session_factory = create_session_factory(engine)

        coordinator = MonitoringCoordinator()

        async with httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
        ) as http_client:
            execution = await run_monitoring_job(
                session_factory=session_factory,
                http_client=http_client,
                coordinator=coordinator,
                max_concurrency=settings.monitoring_max_concurrency,
            )

        if execution is None:
            return {
                "status": "skipped",
            }

        run = execution.run

        return {
            "status": "completed",
            "run_id": run.id,
            "total": run.total,
            "up": run.up,
            "down": run.down,
        }

    finally:
        await engine.dispose()


def lambda_handler(
    event: dict[str, object],
    context: object,
) -> dict[str, str | int]:
    settings = get_settings()

    configure_logging(settings)

    return asyncio.run(
        run_scheduled_monitoring(settings),
    )
