from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from asgi_lifespan import LifespanManager
from fastapi import FastAPI

from service_monitor.api.app import create_app
from service_monitor.api.dependencies import get_checker
from service_monitor.models import CheckResult, ServiceConfig


class FakeServiceChecker:
    async def check(
        self,
        service: ServiceConfig,
    ) -> CheckResult:
        return CheckResult(
            name=service.name,
            url=service.url,
            status_code=200,
            response_time=100.0,
            error=None,
        )


class MixedServiceChecker:
    async def check(
        self,
        service: ServiceConfig,
    ) -> CheckResult:
        status_code = 200
        if service.name == "HTTP 503":
            status_code = 503
        if service.name == "Timeout Test" or service.name == "Invalid Domain":
            status_code = None

        return CheckResult(
            name=service.name,
            url=service.url,
            status_code=status_code,
            response_time=100.0,
            error=None,
        )


@pytest.fixture
def fake_checker(
    app: FastAPI,
) -> FakeServiceChecker:
    checker = FakeServiceChecker()
    app.dependency_overrides[get_checker] = lambda: checker

    return checker


@pytest.fixture
def mixed_checker(
    app: FastAPI,
) -> MixedServiceChecker:
    checker = MixedServiceChecker()
    app.dependency_overrides[get_checker] = lambda: checker

    return checker


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest_asyncio.fixture
async def api_client(
    app: FastAPI,
) -> AsyncIterator[httpx.AsyncClient]:
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(
            app=manager.app,
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            yield client


async def test_root(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Service Monitor API",
    }


async def test_health(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
    }


async def test_list_services(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services")

    assert response.status_code == 200
    data = response.json()

    assert len(data) == 5
    assert data[0]["name"] == "Google"
    assert data[0]["url"] == "https://google.com"


async def test_create_check(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
) -> None:
    response = await api_client.post(
        "/checks",
        json={"max_concurrency": 3},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["up"] == 5
    assert data["down"] == 0
    assert data["execution_time"] >= 0
    assert len(data["results"]) == 5

    for result in data["results"]:
        assert result["status"] == "UP"
        assert result["status_code"] == 200
        assert result["is_healthy"] is True
        assert result["error"] is None
        assert result["response_time"] == 100.0


@pytest.mark.parametrize(
    "body",
    [
        {"max_concurrency": 0},
        {"max_concurrency": -1},
        {"max_concurrency": 21},
        {"max_concurrency": "abc"},
        {"max_concurrency": None},
        {"unknown_field": True},
    ],
)
async def test_invalid_check_request(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
    body: dict[str, object],
) -> None:
    response = await api_client.post(
        "/checks",
        json=body,
    )
    assert response.status_code == 422
    assert "detail" in response.json()


async def test_create_check_default_concurrency(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
) -> None:
    response = await api_client.post("/checks", json={})
    assert response.status_code == 200
    assert response.json()["total"] == 5


async def test_create_mixed_check(
    api_client: httpx.AsyncClient,
    mixed_checker: MixedServiceChecker,
) -> None:
    response = await api_client.post(
        "/checks",
        json={"max_concurrency": 3},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["up"] == 2
    assert data["down"] == 3
    assert data["execution_time"] >= 0
    assert len(data["results"]) == 5

    for result in data["results"]:
        assert result["error"] is None
        assert result["response_time"] == 100.0
        if result["name"] == "Google" or result["name"] == "GitHub":
            assert result["status"] == "UP"
            assert result["status_code"] == 200
            assert result["is_healthy"] is True
        if result["name"] == "Timeout Test" or result["name"] == "Invalid Domain":
            assert result["status"] == "DOWN"
            assert result["status_code"] == None
            assert result["is_healthy"] is False
        if result["name"] == "HTTP 503":
            assert result["status"] == "DOWN"
            assert result["status_code"] == 503
            assert result["is_healthy"] is False
