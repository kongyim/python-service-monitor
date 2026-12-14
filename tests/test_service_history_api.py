from datetime import UTC, datetime, timedelta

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
async def seeded_service_history(
    fake_check_repository: FakeCheckRepository,
) -> FakeCheckRepository:
    base_time = datetime(
        2026,
        12,
        1,
        12,
        0,
        tzinfo=UTC,
    )

    statuses = [200, 503, None, 204, 404]

    for index, status_code in enumerate(statuses):
        completed_at = base_time + timedelta(days=index)

        results = [
            ServiceCheckResult(
                service_id=1,
                result=CheckResult(
                    name="Google",
                    url="https://google.com",
                    status_code=status_code,
                    response_time=100.0 * (index + 1),
                    error=("Request timed out" if status_code is None else None),
                ),
            ),
            ServiceCheckResult(
                service_id=2,
                result=CheckResult(
                    name="GitHub",
                    url="https://github.com",
                    status_code=200,
                    response_time=150.0,
                    error=None,
                ),
            ),
        ]

        await fake_check_repository.create_run(
            started_at=completed_at - timedelta(seconds=1),
            completed_at=completed_at,
            results=results,
        )

    return fake_check_repository


async def test_list_service_history(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get("/services/1/checks")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert len(data["items"]) == 5

    assert all(item["service_id"] == 1 for item in data["items"])

    assert [item["status_code"] for item in data["items"]] == [404, 204, None, 503, 200]


async def test_filter_up_history(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params={"status": "UP"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2

    assert [item["status_code"] for item in data["items"]] == [204, 200]


async def test_filter_down_history(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params={"status": "DOWN"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3

    assert [item["status_code"] for item in data["items"]] == [404, None, 503]


async def test_service_history_pagination(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params={
            "offset": 1,
            "limit": 2,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["offset"] == 1
    assert data["limit"] == 2

    assert [item["status_code"] for item in data["items"]] == [204, None]


async def test_service_history_date_range(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params={
            "start_at": "2026-12-02T12:00:00Z",
            "end_at": "2026-12-05T12:00:00Z",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3

    assert [item["status_code"] for item in data["items"]] == [204, None, 503]


async def test_service_history_combined_filters(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params={
            "status": "DOWN",
            "start_at": "2026-12-03T00:00:00Z",
            "limit": 1,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2
    assert len(data["items"]) == 1

    assert data["items"][0]["status_code"] == 404


async def test_empty_service_history(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/1/checks")

    assert response.status_code == 200

    assert response.json() == {
        "items": [],
        "total": 0,
        "offset": 0,
        "limit": 20,
    }


async def test_service_history_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/999999/checks")

    assert response.status_code == 404

    assert response.json() == {"detail": "Service not found"}


async def test_inactive_service_history(
    api_client: httpx.AsyncClient,
    seeded_service_history: FakeCheckRepository,
) -> None:
    delete_response = await api_client.delete("/services/1")

    assert delete_response.status_code == 204

    response = await api_client.get("/services/1/checks")

    assert response.status_code == 200
    assert response.json()["total"] == 5


@pytest.mark.parametrize(
    "params",
    [
        {"offset": -1},
        {"limit": 0},
        {"limit": 101},
        {"status": "UNKNOWN"},
        {"start_at": "invalid-date"},
        {"start_at": "2026-12-01T12:00:00"},
        {
            "start_at": "2026-12-05T00:00:00Z",
            "end_at": "2026-12-01T00:00:00Z",
        },
        {
            "start_at": "2026-12-01T00:00:00Z",
            "end_at": "2026-12-01T00:00:00Z",
        },
        {"unknown": "value"},
    ],
)
async def test_invalid_service_history_query(
    api_client: httpx.AsyncClient,
    params: dict[str, str | int],
) -> None:
    response = await api_client.get(
        "/services/1/checks",
        params=params,
    )

    assert response.status_code == 422
