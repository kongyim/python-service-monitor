import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from httpx import ASGITransport, AsyncClient
from starlette.types import Scope

from service_monitor.api.middleware import (
    RequestContextMiddleware,
)
from service_monitor.logging_context import (
    get_correlation_id,
    get_request_id,
    get_trigger,
    logging_context,
)
from service_monitor.logging_filters import ContextFilter


def get_middleware_events(
    caplog: pytest.LogCaptureFixture,
) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if (
            record.name == "service_monitor.api.middleware" and hasattr(record, "event")
        )
    ]


@pytest.fixture
def contextual_caplog(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    context_filter = ContextFilter()

    caplog.handler.addFilter(context_filter)

    caplog.set_level(
        logging.INFO,
        logger="service_monitor.api.middleware",
    )

    try:
        yield caplog

    finally:
        caplog.handler.removeFilter(context_filter)


@pytest.fixture
def middleware_app() -> FastAPI:
    app = FastAPI()

    app.add_middleware(RequestContextMiddleware)

    @app.get("/context")
    async def read_context() -> dict[str, str | None]:
        return {
            "request_id": get_request_id(),
            "correlation_id": get_correlation_id(),
            "trigger": get_trigger(),
        }

    @app.get("/error")
    async def raise_error() -> None:
        raise RuntimeError("Unexpected endpoint failure")

    @app.get("/stream")
    async def stream_context() -> StreamingResponse:
        async def generate() -> AsyncIterator[str]:
            yield f"{get_request_id()}\n"
            yield f"{get_request_id()}\n"

        return StreamingResponse(
            generate(),
            media_type="text/plain",
        )

    @app.get("/existing-header")
    async def existing_header() -> JSONResponse:
        return JSONResponse(
            content={"status": "ok"},
            headers={"X-Request-ID": "endpoint-id"},
        )

    @app.get("/validate")
    async def validate(count: int) -> dict[str, int]:
        return {"count": count}

    return app


@pytest.fixture
async def middleware_client(middleware_app: FastAPI):
    async with AsyncClient(
        transport=ASGITransport(app=middleware_app),
        base_url="http://testserver",
    ) as client:
        yield client


async def test_generates_request_id(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get("/context")

    assert response.status_code == 200

    request_id = response.headers["X-Request-ID"]

    assert UUID(request_id).version == 4
    assert response.json()["request_id"] == request_id


async def test_preserves_valid_request_id(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get(
        "/context",
        headers={"X-Request-ID": "req-001"},
    )

    assert response.headers["X-Request-ID"] == "req-001"
    assert response.json()["request_id"] == "req-001"


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "hello world",
        "a" * 65,
        "invalid/id",
        "invalid@id",
    ],
)
async def test_replaces_invalid_request_id(
    middleware_client: AsyncClient,
    invalid_id: str,
) -> None:
    response = await middleware_client.get(
        "/context",
        headers={"X-Request-ID": invalid_id},
    )

    request_id = response.headers["X-Request-ID"]

    assert request_id != invalid_id
    assert UUID(request_id).version == 4


async def test_replaces_duplicate_request_ids(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get(
        "/context",
        headers=[
            ("X-Request-ID", "first-id"),
            ("X-Request-ID", "second-id"),
        ],
    )

    request_id = response.headers["X-Request-ID"]

    assert UUID(request_id).version == 4


async def test_request_id_in_not_found_response(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get(
        "/missing",
        headers={"X-Request-ID": "missing-test"},
    )

    assert response.status_code == 404

    assert response.headers["X-Request-ID"] == "missing-test"


async def test_request_context_is_restored(
    middleware_client: AsyncClient,
) -> None:
    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="scheduled",
    ):
        response = await middleware_client.get(
            "/context",
            headers={"X-Request-ID": "inner-request"},
        )

        assert response.json() == {
            "request_id": "inner-request",
            "correlation_id": None,
            "trigger": None,
        }

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "scheduled"

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_unexpected_exception_is_propagated(
    middleware_client: AsyncClient,
) -> None:
    with pytest.raises(
        RuntimeError,
        match="Unexpected endpoint failure",
    ):
        await middleware_client.get(
            "/error",
            headers={
                "X-Request-ID": "error-test",
            },
        )


async def test_context_is_restored_after_request_failure(
    middleware_client: AsyncClient,
) -> None:
    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="scheduled",
    ):
        with pytest.raises(
            RuntimeError,
            match="Unexpected endpoint failure",
        ):
            await middleware_client.get(
                "/error",
                headers={
                    "X-Request-ID": "inner-request",
                },
            )

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "scheduled"

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_unhandled_exception_returns_http_500(
    middleware_app: FastAPI,
) -> None:
    async with AsyncClient(
        transport=ASGITransport(
            app=middleware_app,
            raise_app_exceptions=False,
        ),
        base_url="http://testserver",
    ) as client:
        response = await client.get(
            "/error",
            headers={
                "X-Request-ID": "error-500",
            },
        )

    assert response.status_code == 500
    assert response.text == "Internal Server Error"

    assert "X-Request-ID" not in response.headers


async def test_concurrent_requests_have_isolated_context(
    middleware_app: FastAPI,
    middleware_client: AsyncClient,
) -> None:
    first_ready = asyncio.Event()
    second_ready = asyncio.Event()
    first_checked = asyncio.Event()

    @middleware_app.get("/concurrent")
    async def concurrent_context() -> dict[str, str | None]:
        before = get_request_id()

        if before == "req-A":
            first_ready.set()

            await second_ready.wait()

            after = get_request_id()

            first_checked.set()

        else:
            await first_ready.wait()

            second_ready.set()

            await first_checked.wait()

            after = get_request_id()

        return {
            "before": before,
            "after": after,
        }

    async with asyncio.timeout(2):
        async with asyncio.TaskGroup() as group:
            first = group.create_task(
                middleware_client.get(
                    "/concurrent",
                    headers={
                        "X-Request-ID": "req-A",
                    },
                )
            )

            second = group.create_task(
                middleware_client.get(
                    "/concurrent",
                    headers={
                        "X-Request-ID": "req-B",
                    },
                )
            )

    first_response = first.result()
    second_response = second.result()

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert first_response.json() == {
        "before": "req-A",
        "after": "req-A",
    }

    assert second_response.json() == {
        "before": "req-B",
        "after": "req-B",
    }

    assert first_response.headers["X-Request-ID"] == "req-A"
    assert second_response.headers["X-Request-ID"] == "req-B"

    assert get_request_id() is None


async def test_requests_generate_different_ids(
    middleware_client: AsyncClient,
) -> None:
    first = await middleware_client.get("/context")
    second = await middleware_client.get("/context")

    first_id = first.headers["X-Request-ID"]
    second_id = second.headers["X-Request-ID"]

    assert UUID(first_id).version == 4
    assert UUID(second_id).version == 4

    assert first_id != second_id

    assert first.json()["request_id"] == first_id
    assert second.json()["request_id"] == second_id

    assert get_request_id() is None


async def test_cancelled_request_restores_context(
    middleware_app: FastAPI,
    middleware_client: AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    started = asyncio.Event()
    blocker = asyncio.Event()

    @middleware_app.get("/cancel")
    async def cancellable_endpoint() -> None:
        assert get_request_id() == "cancel-request"

        started.set()

        await blocker.wait()

    async def make_request() -> None:
        with logging_context(
            request_id="outer-request",
            correlation_id="outer-correlation",
            trigger="scheduled",
        ):
            try:
                await middleware_client.get(
                    "/cancel",
                    headers={
                        "X-Request-ID": "cancel-request",
                    },
                )

            finally:
                assert get_request_id() == "outer-request"
                assert get_correlation_id() == "outer-correlation"
                assert get_trigger() == "scheduled"

    task = asyncio.create_task(make_request())

    try:
        async with asyncio.timeout(2):
            await started.wait()

        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

        assert task.cancelled()

    finally:
        if not task.done():
            task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True,
        )

    records = get_middleware_events(
        contextual_caplog,
    )

    assert [vars(record)["event"] for record in records] == [
        "http.request.started",
    ]

    assert get_request_id() is None


@pytest.mark.parametrize(
    "scope_type",
    [
        "lifespan",
        "websocket",
    ],
)
async def test_non_http_scope_passes_through(
    scope_type: str,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    downstream_app = AsyncMock()
    receive = AsyncMock()
    send = AsyncMock()

    middleware = RequestContextMiddleware(
        downstream_app,
    )

    scope: Scope = {
        "type": scope_type,
    }

    with logging_context(
        request_id="outer-request",
        correlation_id="outer-correlation",
        trigger="scheduled",
    ):
        await middleware(
            scope,
            receive,
            send,
        )

        assert get_request_id() == "outer-request"
        assert get_correlation_id() == "outer-correlation"
        assert get_trigger() == "scheduled"

    downstream_app.assert_awaited_once_with(
        scope,
        receive,
        send,
    )

    assert (
        get_middleware_events(
            contextual_caplog,
        )
        == []
    )


async def test_streaming_response_preserves_context(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get(
        "/stream",
        headers={
            "X-Request-ID": "stream-001",
        },
    )

    assert response.status_code == 200

    assert response.headers["X-Request-ID"] == "stream-001"

    assert response.text.splitlines() == [
        "stream-001",
        "stream-001",
    ]

    assert get_request_id() is None


async def test_existing_response_request_id_is_replaced(
    middleware_client: AsyncClient,
) -> None:
    response = await middleware_client.get(
        "/existing-header",
        headers={
            "X-Request-ID": "middleware-id",
        },
    )

    assert response.status_code == 200

    assert response.headers.get_list(
        "X-Request-ID",
    ) == [
        "middleware-id",
    ]


async def test_validation_error_is_completed_request(
    middleware_client: AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    response = await middleware_client.get(
        "/validate",
        params={
            "count": "not-an-integer",
        },
        headers={
            "X-Request-ID": "validation-001",
        },
    )

    assert response.status_code == 422

    assert response.headers["X-Request-ID"] == "validation-001"

    records = get_middleware_events(
        contextual_caplog,
    )

    assert [vars(record)["event"] for record in records] == [
        "http.request.started",
        "http.request.completed",
    ]

    completed = records[-1]

    assert completed.levelno == logging.INFO

    assert vars(completed)["status_code"] == 422

    assert vars(completed)["request_id"] == "validation-001"

    assert completed.exc_info is None


async def test_failure_log_contains_request_context(
    middleware_client: AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(
        RuntimeError,
        match="Unexpected endpoint failure",
    ):
        await middleware_client.get(
            "/error",
            headers={
                "X-Request-ID": "failure-001",
            },
        )

    records = get_middleware_events(
        contextual_caplog,
    )

    assert [vars(record)["event"] for record in records] == [
        "http.request.started",
        "http.request.failed",
    ]

    started, failed = records

    assert vars(started)["request_id"] == "failure-001"
    assert vars(failed)["request_id"] == "failure-001"

    assert failed.levelno == logging.ERROR
    assert failed.exc_info is not None
    assert failed.exc_info[0] is RuntimeError

    assert vars(failed)["status_code"] is None
    assert vars(failed)["duration_ms"] >= 0

    assert not hasattr(failed, "correlation_id")
    assert not hasattr(failed, "trigger")
