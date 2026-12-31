import logging

import httpx

from service_monitor.events import (
    MonitoringEvent,
    MonitoringEventType,
)

logger = logging.getLogger(__name__)


class DiscordNotifier:
    def __init__(
        self,
        client: httpx.AsyncClient,
        webhook_url: str,
        *,
        timeout_seconds: float = 10,
    ) -> None:
        self._client = client
        self._webhook_url = webhook_url
        self._timeout_seconds = timeout_seconds

    async def send(self, event: MonitoringEvent) -> bool:
        message = self._build_message(event)

        try:
            response = await self._client.post(
                self._webhook_url,
                json={
                    "content": message,
                    "allowed_mentions": {"parse": []},
                },
                timeout=self._timeout_seconds,
                follow_redirects=False,
            )

            response.raise_for_status()

        except httpx.HTTPError as exc:
            logger.warning(
                "Discord notification failed: %s",
                type(exc).__name__,
                extra={
                    "event": "notification.failed",
                    "event_id": str(event.event_id),
                    "service_id": event.service_id,
                    "run_id": event.run_id,
                },
            )

            return False

        logger.info(
            "Discord notification sent",
            extra={
                "event": "notification.sent",
                "event_id": str(event.event_id),
                "service_id": event.service_id,
                "run_id": event.run_id,
            },
        )

        return True

    @staticmethod
    def _build_message(event: MonitoringEvent) -> str:
        titles = {
            MonitoringEventType.INITIAL_FAILURE: ("⚠️ Initial Failure"),
            MonitoringEventType.SERVICE_DOWN: ("🔴 Service Down"),
            MonitoringEventType.SERVICE_RECOVERED: ("🟢 Service Recovered"),
        }

        title = titles[event.event_type]

        previous_status = (
            event.previous_status.value
            if event.previous_status is not None
            else "UNKNOWN"
        )

        return (
            f"**{title}**\n"
            f"Service: {event.service_name[:200]}\n"
            f"Status: {previous_status} → "
            f"{event.current_status.value}\n"
            f"HTTP Status: {event.status_code}\n"
            f"Response Time: {event.response_time:.2f} ms\n"
            f"Run ID: {event.run_id}\n"
            f"Time: {event.occurred_at.isoformat()}"
        )
