from datetime import UTC, datetime

import httpx
import pytest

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
