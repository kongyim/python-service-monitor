from typing import Protocol

from service_monitor.models import CheckResult, ServiceConfig


class ServiceChecker(Protocol):
    async def check(self, service: ServiceConfig) -> CheckResult: ...
