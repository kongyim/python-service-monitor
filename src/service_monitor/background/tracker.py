import asyncio
import logging
from collections.abc import Awaitable, Callable
from math import isfinite

logger = logging.getLogger(__name__)


class ScheduledJobTracker:
    def __init__(self) -> None:
        self._accepting = True
        self._active_tasks: set[asyncio.Task[object]] = set()

    @property
    def is_accepting(self) -> bool:
        return self._accepting

    @property
    def active_count(self) -> int:
        return len(self._active_tasks)

    def stop_accepting(self) -> None:
        self._accepting = False

    async def run[T](
        self,
        job: Callable[[], Awaitable[T]],
    ) -> T | None:
        if not self._accepting:
            return None

        task = asyncio.current_task()

        if task is None:
            raise RuntimeError("Scheduled job must run inside an asyncio task")

        self._active_tasks.add(task)

        try:
            return await job()
        finally:
            self._active_tasks.discard(task)

    async def drain(
        self,
        *,
        timeout_seconds: float,
    ) -> None:
        if not isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and greater than 0")

        self.stop_accepting()

        tasks = set(self._active_tasks)

        if not tasks:
            return

        if asyncio.current_task() in tasks:
            raise RuntimeError("A tracked job cannot drain itself")

        _, pending = await asyncio.wait(
            tasks,
            timeout=timeout_seconds,
        )

        if pending:
            logger.warning(
                "Shutdown timeout reached; cancelling %d scheduled tasks",
                len(pending),
            )

            for task in pending:
                task.cancel()

            await asyncio.gather(
                *pending,
                return_exceptions=True,
            )
