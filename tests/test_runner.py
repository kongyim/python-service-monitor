import asyncio
from unittest.mock import AsyncMock

import pytest

from service_monitor.models import CheckResult, ServiceConfig
from service_monitor.protocols import ServiceChecker
from service_monitor.runner import run_checks


class TrackingServiceChecker:
    def __init__(self) -> None:
        self.active_checks = 0
        self.max_active_checks = 0

    async def check(
        self,
        service: ServiceConfig,
    ) -> CheckResult:
        self.active_checks += 1
        self.max_active_checks = max(
            self.max_active_checks,
            self.active_checks,
        )

        try:
            await asyncio.sleep(0.01)

            return CheckResult(
                name=service.name,
                url=service.url,
                status_code=200,
                response_time=10.0,
                error=None,
            )
        finally:
            self.active_checks -= 1


async def test_run_checks_empty_services() -> None:
    checker = AsyncMock(spec=ServiceChecker)

    results = await run_checks(checker, [])

    assert results == []

    checker.check.assert_not_called()


@pytest.mark.parametrize("max_concurrency", [0, -1, -10])
async def test_invalid_concurrency(
    max_concurrency: int,
) -> None:
    checker = AsyncMock(spec=ServiceChecker)
    with pytest.raises(
        ValueError,
        match="max_concurrency must be at least 1",
    ):
        await run_checks(
            checker,
            [],
            max_concurrency=max_concurrency,
        )
    checker.check.assert_not_called()


@pytest.mark.parametrize(
    "max_concurrency",
    [1, 2, 3, 5, 10],
)
async def test_concurrency_limit(max_concurrency: int) -> None:
    services = [
        ServiceConfig(
            name=f"Service {i}",
            url=f"https://example.com/{i}",
        )
        for i in range(1, 11)
    ]

    checker = TrackingServiceChecker()

    results = await run_checks(checker, services, max_concurrency=max_concurrency)

    assert len(results) == len(services)
    assert checker.max_active_checks == max_concurrency
    assert checker.active_checks == 0
    assert [result.name for result in results] == [service.name for service in services]


async def test_task_group_exception() -> None:
    checker = AsyncMock(spec=ServiceChecker)

    checker.check.side_effect = RuntimeError("Unexpected error")

    services = [
        ServiceConfig("Service 1", "https://example.com/1"),
        ServiceConfig("Service 2", "https://example.com/2"),
    ]

    with pytest.raises(ExceptionGroup) as exc_info:
        await run_checks(checker, services)

    assert any(
        isinstance(error, RuntimeError) and str(error) == "Unexpected error"
        for error in exc_info.value.exceptions
    )
