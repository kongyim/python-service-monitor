import logging
import re
from urllib.parse import urlsplit

import httpx

from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.settings import Settings

logger = logging.getLogger(__name__)

WEBHOOK_PATH_PATTERN = re.compile(r"/api/webhooks/[0-9]+/[A-Za-z0-9_-]+")


def is_valid_webhook_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)

        return (
            parsed.scheme == "https"
            and parsed.netloc == "discord.com"
            and WEBHOOK_PATH_PATTERN.fullmatch(parsed.path) is not None
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def create_notifier(
    client: httpx.AsyncClient,
    settings: Settings,
) -> DiscordNotifier | None:
    if not settings.notifications_enabled:
        return None

    webhook_url = settings.discord_webhook_url

    if webhook_url is None:
        return None

    url = webhook_url.get_secret_value().strip()

    if not url:
        return None

    if not is_valid_webhook_url(url):
        logger.warning(
            "Invalid Discord webhook URL; notifications disabled",
            extra={"event": "notification.invalid_config"},
        )
        return None

    return DiscordNotifier(
        client=client,
        webhook_url=url,
        timeout_seconds=settings.notification_timeout_seconds,
    )
