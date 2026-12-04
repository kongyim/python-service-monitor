import pytest
import pytest_asyncio
import httpx
from unittest.mock import AsyncMock, patch
from collections.abc import AsyncIterator


from service_monitor.checker import HttpServiceChecker, MockServiceChecker
from service_monitor.models import ServiceConfig, ServiceStatus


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


async def test_mock_service_checker(service_config: ServiceConfig) -> None:
    with patch(
        "service_monitor.checker.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        checker = MockServiceChecker()
        result = await checker.check(service_config)
    mock_sleep.assert_awaited_once_with(1)

    assert result.name == service_config.name
    assert result.url == service_config.url
    assert result.status_code == 200
    assert result.response_time == 1000.0
    assert result.error is None


async def test_check_with_fixture(
    http_client: httpx.AsyncClient,
    service_config: ServiceConfig,
) -> None:
    checker = HttpServiceChecker(http_client)
    result = await checker.check(service_config)

    assert result.status_code == 200
    assert result.is_healthy
