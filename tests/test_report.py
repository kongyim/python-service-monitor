from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio

from service_monitor.checker import HttpServiceChecker
from service_monitor.models import CheckResult, ServiceConfig
from service_monitor.report import (
    print_service_table,
    print_summary,
)


@pytest.fixture
def check_results() -> list[CheckResult]:
    return [
        CheckResult(
            name="Google",
            url="https://google.com",
            status_code=200,
            response_time=100.0,
            error=None,
        ),
        CheckResult(
            name="GitHub",
            url="https://github.com",
            status_code=200,
            response_time=200.0,
            error=None,
        ),
        CheckResult(
            name="Timeout Test",
            url="https://google.com",
            status_code=None,
            response_time=500.0,
            error="Request timed out",
        ),
    ]


def test_print_service_table(
    check_results: list[CheckResult],
    capsys: pytest.CaptureFixture[str],
) -> None:
    print_service_table(check_results)

    output = capsys.readouterr().out

    assert "Service Monitor" in output
    assert "Google" in output
    assert "GitHub" in output
    assert "Timeout Test" in output
    assert "UP" in output
    assert "DOWN" in output
    assert "Request timed out" in output


def test_print_summary(
    check_results: list[CheckResult],
    capsys: pytest.CaptureFixture[str],
) -> None:
    print_summary(check_results)

    output = capsys.readouterr().out

    assert "Total Services: 3" in output
    assert "UP: 2" in output
    assert "DOWN: 1" in output
    assert "Failed Services: Timeout Test" in output
    assert "Average Check Duration: 266.67 ms" in output
    assert "Average Healthy Response: 150.00 ms" in output
    assert "Slowest Check: Timeout Test" in output
    assert "Check Success Rate: 66.67%" in output


def test_print_summary_empty_services(
    capsys: pytest.CaptureFixture[str],
) -> None:
    print_summary([])
    output = capsys.readouterr().out
    assert "No services available" in output


def test_print_summary_all_down(
    capsys: pytest.CaptureFixture[str],
) -> None:
    services = [
        CheckResult(
            name="Failed Service",
            url="https://example.com",
            status_code=503,
            response_time=100.0,
            error=None,
        )
    ]

    print_summary(services)

    output = capsys.readouterr().out

    assert "UP: 0" in output
    assert "DOWN: 1" in output
    assert "Average Healthy Response: N/A" in output
    assert "Check Success Rate: 0.00%" in output


def test_print_summary_all_up(
    capsys: pytest.CaptureFixture[str],
) -> None:
    services = [
        CheckResult(
            name="Healthy Service",
            url="https://example.com",
            status_code=200,
            response_time=100.0,
            error=None,
        )
    ]

    print_summary(services)

    output = capsys.readouterr().out

    assert "UP: 1" in output
    assert "DOWN: 0" in output
    assert "Failed Services: None" in output
    assert "Check Success Rate: 100.00%" in output


@pytest.fixture
def service_config() -> ServiceConfig:
    return ServiceConfig(
        name="Test Service",
        url="https://example.com",
    )


@pytest_asyncio.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(
        transport=transport,
    ) as client:
        yield client


async def test_check_with_fixture(
    http_client: httpx.AsyncClient,
    service_config: ServiceConfig,
) -> None:
    checker = HttpServiceChecker(http_client)
    result = await checker.check(service_config)

    assert result.status_code == 200
    assert result.is_healthy
