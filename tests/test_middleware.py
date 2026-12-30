from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from service_monitor.api.middleware import (
    RequestContextMiddleware,
)
from service_monitor.logging_context import (
    get_correlation_id,
    get_request_id,
    get_trigger,
    logging_context,
)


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
