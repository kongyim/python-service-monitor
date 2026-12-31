import json
from datetime import UTC, datetime

import httpx
import pytest

from service_monitor.events import (
    MonitoringEvent,
    MonitoringEventType,
)
from service_monitor.models import ServiceStatus
from service_monitor.notifications.discord import DiscordNotifier

WEBHOOK_URL = "https://discord.example/api/webhooks/test/token"


@pytest.fixture
def monitoring_event() -> MonitoringEvent:
    return MonitoringEvent(
        event_type=MonitoringEventType.SERVICE_DOWN,
        service_id=101,
        service_name="Google",
        service_url="https://google.com",
        run_id=999,
        previous_status=ServiceStatus.UP,
        current_status=ServiceStatus.DOWN,
        occurred_at=datetime.now(UTC),
        status_code=503,
        response_time=125.5,
        error=None,
    )


async def test_send_success(
    monitoring_event: MonitoringEvent,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == WEBHOOK_URL

        payload = json.loads(request.content)

        assert "Service Down" in payload["content"]
        assert "Google" in payload["content"]
        assert "UP → DOWN" in payload["content"]
        assert "503" in payload["content"]
        assert "125.50 ms" in payload["content"]
        assert "Run ID: 999" in payload["content"]
        assert payload["allowed_mentions"] == {"parse": []}

        return httpx.Response(204)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        notifier = DiscordNotifier(client, WEBHOOK_URL)

        result = await notifier.send(monitoring_event)

    assert result is True


@pytest.mark.parametrize(
    "status_code",
    [400, 401, 403, 404, 429, 500, 503],
)
async def test_send_http_failure(
    monitoring_event: MonitoringEvent,
    status_code: int,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code)

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        notifier = DiscordNotifier(client, WEBHOOK_URL)

        result = await notifier.send(monitoring_event)

    assert result is False


async def test_send_timeout(
    monitoring_event: MonitoringEvent,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        notifier = DiscordNotifier(client, WEBHOOK_URL)

        result = await notifier.send(monitoring_event)

    assert result is False


async def test_send_connection_error(
    monitoring_event: MonitoringEvent,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(transport=transport) as client:
        notifier = DiscordNotifier(client, WEBHOOK_URL)

        result = await notifier.send(monitoring_event)

    assert result is False


async def test_send_does_not_follow_redirects(
    monitoring_event: MonitoringEvent,
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)

        return httpx.Response(
            307,
            headers={
                "Location": "https://other.example/webhook",
            },
        )

    transport = httpx.MockTransport(handler)

    async with httpx.AsyncClient(
        transport=transport,
        follow_redirects=True,
    ) as client:
        notifier = DiscordNotifier(client, WEBHOOK_URL)

        result = await notifier.send(monitoring_event)

    assert result is False
    assert len(requests) == 1
