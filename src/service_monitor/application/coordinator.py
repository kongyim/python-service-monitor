import asyncio

from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
from service_monitor.application.monitoring import MonitoringService
from service_monitor.models import MonitoringExecution


class MonitoringCoordinator:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()

        self._draining = False

        self._idle_event = asyncio.Event()
        self._idle_event.set()

    @property
    def is_running(self) -> bool:
        return self._lock.locked()

    @property
    def is_draining(self) -> bool:
        return self._draining

    def begin_draining(self) -> None:
        self._draining = True

    async def wait_until_idle(self) -> None:
        await self._idle_event.wait()

    async def run(
        self,
        monitoring_service: MonitoringService,
        *,
        max_concurrency: int = 5,
    ) -> MonitoringExecution:
        if self._draining:
            raise MonitoringShuttingDownError("Monitoring is shutting down")

        if self._lock.locked():
            raise MonitoringBusyError("A monitoring run is already in progress")

        async with self._lock:
            self._idle_event.clear()

            try:
                return await monitoring_service.run(
                    max_concurrency=max_concurrency,
                )
            finally:
                self._idle_event.set()
