import asyncio
import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

BackgroundJob = Callable[[], Awaitable[object]]


async def run_periodic_job(
    job: BackgroundJob,
    *,
    interval_seconds: float,
) -> None:
    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be greater than 0")

    while True:
        try:
            await job()

        except Exception:
            logger.exception("Background job failed")

        await asyncio.sleep(interval_seconds)


async def stop_background_task(
    task: asyncio.Task[None],
) -> None:
    task.cancel()

    try:
        await task

    except asyncio.CancelledError:
        if not task.cancelled():
            raise
