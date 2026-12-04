import httpx
import pytest

from service_monitor.checker import HttpServiceChecker
from service_monitor.models import ServiceConfig, ServiceStatus


@pytest.fixture
def service_config() -> ServiceConfig:
    return ServiceConfig(
        name="Test Service",
        url="https://example.com",
    )


@pytest.mark.parametrize(
    ("status_code", "expected_status"),
    [
        (200, ServiceStatus.UP),
        (204, ServiceStatus.UP),
        (301, ServiceStatus.DOWN),
        (404, ServiceStatus.DOWN),
        (500, ServiceStatus.DOWN),
        (503, ServiceStatus.DOWN),
    ],
)
async def test_check_http_status(
    status_code: int,
    expected_status: ServiceStatus,
    service_config: ServiceConfig,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        checker = HttpServiceChecker(client)
        result = await checker.check(service_config)

        assert result.status_code == status_code
        assert result.status == expected_status
        assert result.error is None
        assert result.response_time >= 0


async def test_check_timeout(
    service_config: ServiceConfig,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request,
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        checker = HttpServiceChecker(client)

        result = await checker.check(service_config)

        assert result.status_code is None
        assert result.status == ServiceStatus.DOWN
        assert result.error == "Request timed out"


async def test_check_connection_error(
    service_config: ServiceConfig,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Connection refused",
            request=request,
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        checker = HttpServiceChecker(client)

        result = await checker.check(service_config)

        assert result.status_code is None
        assert result.status == ServiceStatus.DOWN
        assert result.error == "Connection refused"
