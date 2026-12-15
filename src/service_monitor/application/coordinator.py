import asyncio

from service_monitor.application.errors import MonitoringBusyError
from service_monitor.application.monitoring import MonitoringService
from service_monitor.models import MonitoringExecution


class MonitoringCoordinator:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()

    @property
    def is_running(self) -> bool:
        return self._lock.locked()

    async def run(
        self,
        monitoring_service: MonitoringService,
        *,
        max_concurrency: int = 5,
    ) -> MonitoringExecution:
        if self._lock.locked():
            raise MonitoringBusyError("A monitoring run is already in progress")

        async with self._lock:
            return await monitoring_service.run(
                max_concurrency=max_concurrency,
            )
