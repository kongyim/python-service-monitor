import httpx
import pytest
from fastapi import FastAPI

from service_monitor.api.dependencies import get_checker
from service_monitor.models import CheckResult, ServiceConfig
from tests.fakes.check_repository import (
    FakeCheckRepository,
)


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
        status_code: int | None = 200
        error: str | None = None

        if service.name == "HTTP 503":
            status_code = 503
        elif service.name == "Timeout Test":
            status_code = None
            error = "Request timed out"
        elif service.name == "Invalid Domain":
            status_code = None
            error = "Connection failed"

        return CheckResult(
            name=service.name,
            url=service.url,
            status_code=status_code,
            response_time=100.0,
            error=error,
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

    expected = {
        "Google": (200, "UP", True, None),
        "GitHub": (200, "UP", True, None),
        "HTTP 503": (503, "DOWN", False, None),
        "Timeout Test": (None, "DOWN", False, "Request timed out"),
        "Invalid Domain": (None, "DOWN", False, "Connection failed"),
    }
    assert {result["name"] for result in data["results"]} == set(expected)

    for result in data["results"]:
        assert result["response_time"] == 100.0
        assert (
            result["status_code"],
            result["status"],
            result["is_healthy"],
            result["error"],
        ) == expected[result["name"]]


async def test_check_active_servcies_only(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
) -> None:
    delete_reponse = await api_client.delete("/services/1")
    assert delete_reponse.status_code == 204

    response = await api_client.post(
        "/checks",
        json={},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 4
    assert data["up"] == 4
    assert data["down"] == 0

    assert all(result["name"] != "Google" for result in data["results"])


async def test_check_no_active_servcies(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
) -> None:
    for service_id in range(1, 6):
        delete_reponse = await api_client.delete(f"/services/{service_id}")
        assert delete_reponse.status_code == 204

    response = await api_client.post(
        "/checks",
        json={},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 0
    assert data["up"] == 0
    assert data["down"] == 0

    assert data["results"] == []


async def test_check_run_metadata(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
) -> None:
    response = await api_client.post("/checks", json={})

    assert response.status_code == 200

    data = response.json()

    assert data["run_id"] == 1
    assert "started_at" in data
    assert "completed_at" in data


async def test_check_results_are_persisted(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
    fake_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.post("/checks", json={})

    assert response.status_code == 200

    data = response.json()

    assert len(fake_check_repository.runs) == 1

    run = fake_check_repository.runs[0]

    assert run.id == data["run_id"]
    assert run.total == 5
    assert run.up == 5
    assert run.down == 0

    assert run.completed_at >= run.started_at

    results = fake_check_repository.results_by_run[run.id]

    assert len(results) == 5

    assert [item.service_id for item in results] == [1, 2, 3, 4, 5]

    assert all(item.result.is_healthy for item in results)


async def test_persist_mixed_results(
    api_client: httpx.AsyncClient,
    mixed_checker: MixedServiceChecker,
    fake_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.post(
        "/checks",
        json={},
    )

    assert response.status_code == 200

    run = fake_check_repository.runs[0]

    assert run.total == 5
    assert run.up == 2
    assert run.down == 3

    results = fake_check_repository.results_by_run[run.id]

    actual = {item.service_id: item.result.status_code for item in results}

    assert actual == {
        1: 200,
        2: 200,
        3: 503,
        4: None,
        5: None,
    }


async def test_multiple_check_runs(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
    fake_check_repository: FakeCheckRepository,
) -> None:
    first = await api_client.post("/checks", json={})

    second = await api_client.post("/checks", json={})

    assert first.status_code == 200
    assert second.status_code == 200

    assert len(fake_check_repository.runs) == 2

    assert len(fake_check_repository.results_by_run[1]) == 5

    assert len(fake_check_repository.results_by_run[2]) == 5


async def test_persist_active_services_only(
    api_client: httpx.AsyncClient,
    fake_checker: FakeServiceChecker,
    fake_check_repository: FakeCheckRepository,
) -> None:
    delete_response = await api_client.delete("/services/1")

    assert delete_response.status_code == 204

    response = await api_client.post("/checks", json={})

    assert response.status_code == 200

    run = fake_check_repository.runs[0]

    assert run.total == 4

    results = fake_check_repository.results_by_run[run.id]

    assert {item.service_id for item in results} == {2, 3, 4, 5}
