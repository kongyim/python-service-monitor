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
async def seeded_service_stats(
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


async def test_get_service_stats(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    response = await api_client.get("/services/1/stats")

    assert response.status_code == 200

    data = response.json()

    assert data["service_id"] == 1
    assert data["total_checks"] == 5
    assert data["up"] == 2
    assert data["down"] == 3

    assert data["success_rate"] == pytest.approx(40.0)

    assert data["avg_response_time"] == pytest.approx(300.0)

    assert data["min_response_time"] == 100.0
    assert data["max_response_time"] == 500.0

    assert data["avg_healthy_response_time"] == pytest.approx(250.0)


async def test_all_healthy_service_stats(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    response = await api_client.get("/services/2/stats")

    assert response.status_code == 200

    data = response.json()

    assert data["total_checks"] == 5
    assert data["up"] == 5
    assert data["down"] == 0
    assert data["success_rate"] == 100.0
    assert data["avg_response_time"] == 150.0
    assert data["avg_healthy_response_time"] == 150.0


async def test_all_unhealthy_service_stats(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/stats",
        params={
            "start_at": "2026-12-02T00:00:00Z",
            "end_at": "2026-12-04T00:00:00Z",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_checks"] == 2
    assert data["up"] == 0
    assert data["down"] == 2
    assert data["success_rate"] == 0.0
    assert data["avg_response_time"] == 250.0
    assert data["avg_healthy_response_time"] is None


async def test_empty_service_stats(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/1/stats")

    assert response.status_code == 200

    assert response.json() == {
        "service_id": 1,
        "total_checks": 0,
        "up": 0,
        "down": 0,
        "success_rate": None,
        "avg_response_time": None,
        "min_response_time": None,
        "max_response_time": None,
        "avg_healthy_response_time": None,
    }


async def test_service_stats_date_range(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/stats",
        params={
            "start_at": "2026-12-02T12:00:00Z",
            "end_at": "2026-12-05T12:00:00Z",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_checks"] == 3
    assert data["up"] == 1
    assert data["down"] == 2

    assert data["success_rate"] == pytest.approx(100 / 3)

    assert data["avg_response_time"] == 300.0
    assert data["min_response_time"] == 200.0
    assert data["max_response_time"] == 400.0
    assert data["avg_healthy_response_time"] == 400.0


async def test_service_stats_no_matching_dates(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    response = await api_client.get(
        "/services/1/stats",
        params={
            "start_at": "2027-01-01T00:00:00Z",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_checks"] == 0
    assert data["success_rate"] is None
    assert data["avg_response_time"] is None


async def test_service_stats_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/999999/stats")

    assert response.status_code == 404

    assert response.json() == {"detail": "Service not found"}


async def test_inactive_service_stats(
    api_client: httpx.AsyncClient,
    seeded_service_stats: FakeCheckRepository,
) -> None:
    delete_response = await api_client.delete("/services/1")

    assert delete_response.status_code == 204

    response = await api_client.get("/services/1/stats")

    assert response.status_code == 200
    assert response.json()["total_checks"] == 5


@pytest.mark.parametrize(
    "params",
    [
        {"start_at": "invalid-date"},
        {"start_at": "2026-12-01T12:00:00"},
        {"end_at": "2026-12-01T12:00:00"},
        {
            "start_at": "2026-12-05T00:00:00Z",
            "end_at": "2026-12-01T00:00:00Z",
        },
        {
            "start_at": "2026-12-01T00:00:00Z",
            "end_at": "2026-12-01T00:00:00Z",
        },
        {"status": "UP"},
        {"limit": 10},
        {"unknown": "value"},
    ],
)
async def test_invalid_service_stats_query(
    api_client: httpx.AsyncClient,
    params: dict[str, str | int],
) -> None:
    response = await api_client.get(
        "/services/1/stats",
        params=params,
    )

    assert response.status_code == 422
