import asyncio

from service_monitor.models import CheckResult, ServiceConfig
from service_monitor.protocols import ServiceChecker


async def run_checks(
    checker: ServiceChecker, services: list[ServiceConfig], max_concurrency: int = 5
) -> list[CheckResult]:
    if max_concurrency < 1:
        raise ValueError("max_concurrency must be at least 1")

    semaphore = asyncio.Semaphore(max_concurrency)

    async def limited_check(
        service: ServiceConfig,
    ) -> CheckResult:
        async with semaphore:
            return await checker.check(service)

    # return await asyncio.gather(*(limited_check(service) for service in services))
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(limited_check(service)) for service in services]

    return [task.result() for task in tasks]
