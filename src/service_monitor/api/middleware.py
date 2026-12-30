import logging
import re
from time import perf_counter

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from service_monitor.logging_context import (
    generate_correlation_id,
    logging_context,
)

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"

REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")


def resolve_request_id(headers: Headers) -> str:
    values = headers.getlist(REQUEST_ID_HEADER)

    if len(values) == 1:
        candidate = values[0]

        if REQUEST_ID_PATTERN.fullmatch(candidate):
            return candidate

    return generate_correlation_id()


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = resolve_request_id(headers)

        status_code: int | None = None
        started_at = perf_counter()

        async def send_with_request_id(
            message: Message,
        ) -> None:
            nonlocal status_code

            if message["type"] == "http.response.start":
                status_code = message["status"]

                response_headers = MutableHeaders(
                    scope=message,
                )

                response_headers[REQUEST_ID_HEADER] = request_id

            await send(message)

        with logging_context(
            request_id=request_id,
            correlation_id=None,
            trigger=None,
        ):
            logger.info(
                "HTTP request started",
                extra={
                    "event": "http.request.started",
                },
            )

            try:
                await self._app(
                    scope,
                    receive,
                    send_with_request_id,
                )

            except Exception:
                logger.exception(
                    "HTTP request failed",
                    extra={
                        "event": "http.request.failed",
                        "status_code": status_code,
                        "duration_ms": round(
                            (perf_counter() - started_at) * 1000,
                            2,
                        ),
                    },
                )
                raise

            else:
                logger.info(
                    "HTTP request completed",
                    extra={
                        "event": "http.request.completed",
                        "status_code": status_code,
                        "duration_ms": round(
                            (perf_counter() - started_at) * 1000,
                            2,
                        ),
                    },
                )
