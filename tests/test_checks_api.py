from datetime import UTC, datetime

import httpx
import pytest

from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
)
from tests.fakes.check_repository import (
    FakeCheckRepository,
)


@pytest.fixture
async def seeded_check_repository(
    fake_check_repository: FakeCheckRepository,
) -> FakeCheckRepository:
    now = datetime.now(UTC)

    for _ in range(5):
        await fake_check_repository.create_run(
            started_at=now,
            completed_at=now,
            results=[],
        )

    return fake_check_repository


async def test_list_empty_check_runs(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/checks")

    assert response.status_code == 200

    assert response.json() == {
        "items": [],
        "total": 0,
        "offset": 0,
        "limit": 20,
    }


async def test_list_check_runs(
    api_client: httpx.AsyncClient,
    seeded_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.get("/checks")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["offset"] == 0
    assert data["limit"] == 20

    assert [run["id"] for run in data["items"]] == [5, 4, 3, 2, 1]


async def test_list_check_runs_with_limit(
    api_client: httpx.AsyncClient,
    seeded_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/checks",
        params={"limit": 2},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["limit"] == 2
    assert data["offset"] == 0
    assert len(data["items"]) == 2

    assert [run["id"] for run in data["items"]] == [5, 4]


async def test_list_check_runs_with_offset(
    api_client: httpx.AsyncClient,
    seeded_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/checks",
        params={
            "offset": 2,
            "limit": 2,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["offset"] == 2
    assert data["limit"] == 2

    assert [run["id"] for run in data["items"]] == [3, 2]


async def test_list_check_runs_last_page(
    api_client: httpx.AsyncClient,
    seeded_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/checks",
        params={
            "offset": 4,
            "limit": 2,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == 1


async def test_list_check_runs_offset_out_of_range(
    api_client: httpx.AsyncClient,
    seeded_check_repository: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/checks",
        params={
            "offset": 100,
            "limit": 20,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["items"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": -1},
        {"limit": 101},
        {"limit": "abc"},
        {"offset": "abc"},
    ],
)
async def test_invalid_pagination_parameters(
    api_client: httpx.AsyncClient,
    params: dict[str, str | int],
) -> None:
    response = await api_client.get(
        "/checks",
        params=params,
    )

    assert response.status_code == 422


@pytest.fixture
async def detailed_check_run(
    fake_check_repository: FakeCheckRepository,
) -> int:
    now = datetime.now(UTC)

    results = [
        ServiceCheckResult(
            service_id=15,
            result=CheckResult(
                name="Google",
                url="https://google.com",
                status_code=200,
                response_time=120.0,
                error=None,
            ),
        ),
        ServiceCheckResult(
            service_id=18,
            result=CheckResult(
                name="HTTP 503",
                url="https://httpbin.org/status/503",
                status_code=503,
                response_time=300.0,
                error=None,
            ),
        ),
        ServiceCheckResult(
            service_id=19,
            result=CheckResult(
                name="Timeout Test",
                url="https://httpbin.org/delay/10",
                status_code=None,
                response_time=5000.0,
                error="Request timed out",
            ),
        ),
    ]

    run = await fake_check_repository.create_run(
        started_at=now,
        completed_at=now,
        results=results,
    )

    return run.id


async def test_get_check_run_detail(
    api_client: httpx.AsyncClient,
    detailed_check_run: int,
) -> None:
    response = await api_client.get(f"/checks/{detailed_check_run}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == detailed_check_run
    assert data["total"] == 3
    assert data["up"] == 1
    assert data["down"] == 2
    assert len(data["results"]) == 3


async def test_get_check_run_result_fields(
    api_client: httpx.AsyncClient,
    detailed_check_run: int,
) -> None:
    response = await api_client.get(f"/checks/{detailed_check_run}")

    assert response.status_code == 200

    result = response.json()["results"][0]

    assert result["id"] == 1
    assert result["service_id"] == 15
    assert result["service_name"] == "Google"
    assert result["service_url"] == ("https://google.com")
    assert result["status"] == "UP"
    assert result["status_code"] == 200
    assert result["response_time"] == 120.0
    assert result["error"] is None
    assert result["is_healthy"] is True
    assert "checked_at" in result


async def test_get_check_run_mixed_results(
    api_client: httpx.AsyncClient,
    detailed_check_run: int,
) -> None:
    response = await api_client.get(f"/checks/{detailed_check_run}")

    assert response.status_code == 200

    results = response.json()["results"]

    assert [result["status"] for result in results] == ["UP", "DOWN", "DOWN"]

    assert [result["status_code"] for result in results] == [200, 503, None]

    assert results[1]["error"] is None

    assert results[2]["error"] == ("Request timed out")


async def test_get_check_run_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/checks/999999")

    assert response.status_code == 404

    assert response.json() == {"detail": "Check run not found"}


async def test_get_empty_check_run(
    api_client: httpx.AsyncClient,
    fake_check_repository: FakeCheckRepository,
) -> None:
    now = datetime.now(UTC)

    run = await fake_check_repository.create_run(
        started_at=now,
        completed_at=now,
        results=[],
    )

    response = await api_client.get(f"/checks/{run.id}")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 0
    assert data["up"] == 0
    assert data["down"] == 0
    assert data["results"] == []


@pytest.mark.parametrize(
    "run_id",
    ["0", "-1", "abc"],
)
async def test_invalid_check_run_id(
    api_client: httpx.AsyncClient,
    run_id: str,
) -> None:
    response = await api_client.get(f"/checks/{run_id}")

    assert response.status_code == 422
