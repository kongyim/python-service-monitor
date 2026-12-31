import httpx
import pytest
from pydantic import SecretStr

from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.notifications.factory import (
    create_notifier,
    is_valid_webhook_url,
)
from service_monitor.settings import Settings

WEBHOOK_URL = "https://discord.com/api/webhooks/123456/test_token"


@pytest.mark.parametrize(
    ("enabled", "webhook_url", "expected"),
    [
        (False, WEBHOOK_URL, False),
        (False, None, False),
        (True, None, False),
        (True, "", False),
        (True, "   ", False),
        (True, WEBHOOK_URL, True),
        (True, f"  {WEBHOOK_URL}  ", True),
        (True, "https://example.com/webhook", False),
    ],
)
async def test_create_notifier(
    enabled: bool,
    webhook_url: str | None,
    expected: bool,
) -> None:
    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        notifications_enabled=enabled,
        discord_webhook_url=(
            SecretStr(webhook_url) if webhook_url is not None else None
        ),
        notification_timeout_seconds=5,
    )

    async with httpx.AsyncClient() as client:
        notifier = create_notifier(
            client=client,
            settings=settings,
        )

        if expected:
            assert isinstance(notifier, DiscordNotifier)
        else:
            assert notifier is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (WEBHOOK_URL, True),
        ("", False),
        ("not-a-url", False),
        ("http://discord.com/api/webhooks/123/token", False),
        ("https://example.com/api/webhooks/123/token", False),
        ("https://discord.com.example.com/api/webhooks/123/token", False),
        ("https://discord.com/invalid", False),
        ("https://discord.com/api/webhooks/abc/token", False),
        ("https://discord.com/api/webhooks/123/", False),
        (f"{WEBHOOK_URL}?wait=true", False),
        (f"{WEBHOOK_URL}#fragment", False),
        ("https://discord.com:8080/api/webhooks/123/token", False),
        ("https://[invalid", False),
    ],
)
def test_is_valid_webhook_url(
    url: str,
    expected: bool,
) -> None:
    assert is_valid_webhook_url(url) is expected
