import asyncio

from service_monitor.models import CheckResult, ServiceConfig
from service_monitor.protocols import ServiceChecker


async def run_checks(
    checker: ServiceChecker, services: list[ServiceConfig]
) -> list[CheckResult]:
    return await asyncio.gather(*(checker.check(service) for service in services))
