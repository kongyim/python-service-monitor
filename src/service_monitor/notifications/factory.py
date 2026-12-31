import httpx

from service_monitor.notifications.discord import DiscordNotifier
from service_monitor.settings import Settings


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

    return DiscordNotifier(
        client=client,
        webhook_url=url,
        timeout_seconds=settings.notification_timeout_seconds,
    )
