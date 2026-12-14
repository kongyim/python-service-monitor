import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
    ServiceORM,
)

pytestmark = pytest.mark.integration


async def create_service(
    client: httpx.AsyncClient,
    name: str,
    url: str,
) -> int:

    response = await client.post(
        "/services",
        json={
            "name": name,
            "url": url,
        },
    )

    assert response.status_code == 201, response.text

    return int(response.json()["id"])


async def test_empty_service_list(
    integration_client: httpx.AsyncClient,
) -> None:

    response = await integration_client.get("/services")

    assert response.status_code == 200
    assert response.json() == []


async def test_create_service_persisted(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    async with integration_session_factory() as session:
        service = await session.get(
            ServiceORM,
            service_id,
        )

        assert service is not None
        assert service.name == "Google"
        assert service.url == "https://google.com/"
        assert service.is_active is True


async def test_get_created_service(
    integration_client: httpx.AsyncClient,
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    response = await integration_client.get(f"/services/{service_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == service_id
    assert data["name"] == "Google"
    assert data["is_active"] is True


async def test_duplicate_service_name(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    response = await integration_client.post(
        "/services",
        json={
            "name": "Google",
            "url": "https://example.com",
        },
    )

    assert response.status_code == 409

    async with integration_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(ServiceORM))

        assert count == 1


async def test_recovery_after_duplicate_request(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    duplicate = await integration_client.post(
        "/services",
        json={
            "name": "Google",
            "url": "https://example.com",
        },
    )

    assert duplicate.status_code == 409

    await create_service(
        integration_client,
        "GitHub",
        "https://github.com",
    )

    response = await integration_client.get("/services")

    assert response.status_code == 200

    assert [item["name"] for item in response.json()] == ["Google", "GitHub"]


async def test_update_service(
    integration_client: httpx.AsyncClient,
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    response = await integration_client.patch(
        f"/services/{service_id}",
        json={
            "name": "Google Updated",
        },
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Google Updated"

    stored = await integration_client.get(f"/services/{service_id}")

    assert stored.status_code == 200
    assert stored.json()["name"] == "Google Updated"


async def test_update_duplicate_service_name(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    github_id = await create_service(
        integration_client,
        "GitHub",
        "https://github.com",
    )

    response = await integration_client.patch(
        f"/services/{github_id}",
        json={
            "name": "Google",
        },
    )

    assert response.status_code == 409

    stored = await integration_client.get(f"/services/{github_id}")

    assert stored.status_code == 200
    assert stored.json()["name"] == "GitHub"


async def test_soft_delete_service(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    response = await integration_client.delete(f"/services/{service_id}")

    assert response.status_code == 204

    active = await integration_client.get("/services")

    assert active.status_code == 200
    assert active.json() == []

    async with integration_session_factory() as session:
        service = await session.get(
            ServiceORM,
            service_id,
        )

        assert service is not None
        assert service.is_active is False


async def test_reactivate_service(
    integration_client: httpx.AsyncClient,
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    deleted = await integration_client.delete(f"/services/{service_id}")

    assert deleted.status_code == 204

    response = await integration_client.post(f"/services/{service_id}/reactivate")

    assert response.status_code == 200
    assert response.json()["is_active"] is True

    active = await integration_client.get("/services")

    assert active.status_code == 200
    assert len(active.json()) == 1


async def test_invalid_service_not_persisted(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    response = await integration_client.post(
        "/services",
        json={
            "name": "Invalid",
            "url": "not-a-valid-url",
        },
    )

    assert response.status_code == 422

    async with integration_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(ServiceORM))

        assert count == 0


async def create_monitoring_services(
    client: httpx.AsyncClient,
) -> dict[str, int]:

    services = {
        "Google": "https://google.com",
        "GitHub": "https://github.com",
        "Unavailable": "https://unavailable.example",
        "Timeout": "https://timeout.example",
        "Invalid": "https://invalid.example",
    }

    ids: dict[str, int] = {}

    for name, url in services.items():
        ids[name] = await create_service(
            client,
            name,
            url,
        )

    return ids


async def test_run_monitoring(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_monitoring_services(integration_client)

    response = await integration_client.post(
        "/checks",
        json={
            "max_concurrency": 5,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["run_id"] > 0
    assert data["total"] == 5
    assert data["up"] == 2
    assert data["down"] == 3
    assert len(data["results"]) == 5

    results = {item["name"]: item for item in data["results"]}

    assert results["Google"]["status_code"] == 200
    assert results["GitHub"]["status_code"] == 200

    assert results["Unavailable"]["status_code"] == 503

    assert results["Timeout"]["status_code"] is None
    assert results["Invalid"]["status_code"] is None


async def test_monitoring_results_persisted(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    await create_monitoring_services(integration_client)

    response = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert response.status_code == 200

    run_id = response.json()["run_id"]

    async with integration_session_factory() as session:
        run = await session.get(
            CheckRunORM,
            run_id,
        )

        assert run is not None
        assert run.total == 5
        assert run.up == 2
        assert run.down == 3

        count = await session.scalar(
            select(func.count())
            .select_from(CheckResultORM)
            .where(CheckResultORM.check_run_id == run_id)
        )

        assert count == 5


async def test_empty_monitoring_run(
    integration_client: httpx.AsyncClient,
) -> None:

    response = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 0
    assert data["up"] == 0
    assert data["down"] == 0
    assert data["results"] == []
    assert data["run_id"] > 0


async def test_monitoring_skips_inactive_services(
    integration_client: httpx.AsyncClient,
) -> None:

    ids = await create_monitoring_services(integration_client)

    deleted = await integration_client.delete(f"/services/{ids['Google']}")

    assert deleted.status_code == 204

    response = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 4
    assert data["up"] == 1
    assert data["down"] == 3

    names = {item["name"] for item in data["results"]}

    assert "Google" not in names


async def test_monitoring_timeout(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_service(
        integration_client,
        "Timeout",
        "https://timeout.example",
    )

    response = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert data["up"] == 0
    assert data["down"] == 1

    result = data["results"][0]

    assert result["status"] == "DOWN"
    assert result["status_code"] is None
    assert result["error"] == "Request timed out"
    assert result["is_healthy"] is False


async def test_invalid_monitoring_request(
    integration_client: httpx.AsyncClient,
    integration_session_factory: async_sessionmaker[AsyncSession],
) -> None:

    response = await integration_client.post(
        "/checks",
        json={"max_concurrency": 0},
    )

    assert response.status_code == 422

    async with integration_session_factory() as session:
        count = await session.scalar(select(func.count()).select_from(CheckRunORM))

        assert count == 0


async def test_check_run_history(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    run_ids: list[int] = []

    for _ in range(3):
        response = await integration_client.post(
            "/checks",
            json={"max_concurrency": 5},
        )

        assert response.status_code == 200

        run_ids.append(response.json()["run_id"])

    response = await integration_client.get(
        "/checks",
        params={
            "offset": 0,
            "limit": 2,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 3
    assert data["offset"] == 0
    assert data["limit"] == 2

    assert [item["id"] for item in data["items"]] == [
        run_ids[2],
        run_ids[1],
    ]


async def test_check_run_details(
    integration_client: httpx.AsyncClient,
) -> None:

    await create_monitoring_services(integration_client)

    created = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert created.status_code == 200

    run_id = created.json()["run_id"]

    response = await integration_client.get(f"/checks/{run_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == run_id
    assert data["total"] == 5
    assert data["up"] == 2
    assert data["down"] == 3
    assert len(data["results"]) == 5

    results = {item["service_name"]: item for item in data["results"]}

    assert results["Google"]["status_code"] == 200

    assert results["Unavailable"]["status_code"] == 503

    assert results["Timeout"]["status_code"] is None


async def test_service_history_filtering(
    integration_client: httpx.AsyncClient,
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    first = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert first.status_code == 200

    updated = await integration_client.patch(
        f"/services/{service_id}",
        json={
            "url": "https://unavailable.example",
        },
    )

    assert updated.status_code == 200

    second = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert second.status_code == 200

    response = await integration_client.get(
        f"/services/{service_id}/checks",
        params={
            "status": "DOWN",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert len(data["items"]) == 1

    assert data["items"][0]["status_code"] == 503
    assert data["items"][0]["status"] == "DOWN"


async def test_service_statistics(
    integration_client: httpx.AsyncClient,
) -> None:

    service_id = await create_service(
        integration_client,
        "Google",
        "https://google.com",
    )

    first = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert first.status_code == 200

    updated = await integration_client.patch(
        f"/services/{service_id}",
        json={
            "url": "https://unavailable.example",
        },
    )

    assert updated.status_code == 200

    second = await integration_client.post(
        "/checks",
        json={"max_concurrency": 5},
    )

    assert second.status_code == 200

    response = await integration_client.get(f"/services/{service_id}/stats")

    assert response.status_code == 200

    data = response.json()

    assert data["service_id"] == service_id
    assert data["total_checks"] == 2
    assert data["up"] == 1
    assert data["down"] == 1

    assert data["success_rate"] == pytest.approx(50.0)

    assert data["avg_response_time"] >= 0
    assert data["min_response_time"] >= 0

    assert data["max_response_time"] >= data["min_response_time"]

    assert data["avg_healthy_response_time"] is not None
