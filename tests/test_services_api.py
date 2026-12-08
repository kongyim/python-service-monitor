import httpx
import pytest


async def test_list_services_response(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 5

    service = data[0]

    assert service["id"] == 1
    assert service["name"] == "Google"
    assert service["url"] == "https://google.com"
    assert service["is_active"] is True
    assert "created_at" in service
    assert "updated_at" in service


async def test_get_service(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/1")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == 1
    assert data["name"] == "Google"
    assert data["is_active"] is True


async def test_get_service_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.get("/services/999")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Service not found",
    }


async def test_create_service(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.post(
        "/services",
        json={
            "name": "Example",
            "url": "https://example.com",
        },
    )
    assert response.status_code == 201
    data = response.json()

    assert data["id"] == 6
    assert data["name"] == "Example"
    assert data["url"] == "https://example.com/"
    assert data["is_active"] is True

    get_response = await api_client.get(
        f"/services/{data['id']}",
    )

    assert get_response.status_code == 200
    assert get_response.json() == data


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "Example"},
        {"url": "https://example.com"},
        {"name": "", "url": "https://example.com"},
        {"name": "   ", "url": "https://example.com"},
        {"name": "a" * 101, "url": "https://example.com"},
        {"name": "Example", "url": "invalid-url"},
        {"name": "Example", "url": "ftp://example.com"},
        {
            "name": "Example",
            "url": "https://example.com",
            "unknown": True,
        },
    ],
)
async def test_invalid_create_service(
    api_client: httpx.AsyncClient,
    body: dict[str, object],
) -> None:
    response = await api_client.post(
        "/services",
        json=body,
    )
    assert response.status_code == 422
    assert "detail" in response.json()


async def test_update_service_name(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.patch(
        "/services/1",
        json={"name": "Google UK"},
    )
    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "Google UK"
    assert data["url"] == "https://google.com"
    assert data["is_active"] is True


async def test_update_service_url(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.patch(
        "/services/1",
        json={"url": "https://www.google.co.uk"},
    )
    assert response.status_code == 200
    data = response.json()

    assert data["name"] == "Google"
    assert data["url"] == "https://www.google.co.uk/"
    assert data["is_active"] is True


async def test_update_service_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.patch(
        "/services/999",
        json={"name": "New Name"},
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": None},
        {"url": None},
        {"is_active": None},
        {"name": ""},
        {"name": "   "},
        {"url": "invalid-url"},
        {"unknown": True},
    ],
)
async def test_invalid_update_service(
    api_client: httpx.AsyncClient, body: dict[str, object]
) -> None:
    response = await api_client.patch(
        "/services/1",
        json=body,
    )
    assert response.status_code == 422


async def test_delete_service(
    api_client: httpx.AsyncClient,
) -> None:

    response = await api_client.delete("/services/1")

    assert response.status_code == 204
    assert response.content == b""

    get_response = await api_client.get("/services/1")

    assert get_response.status_code == 200
    assert get_response.json()["is_active"] is False


async def test_delete_service_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.delete("/services/999")

    assert response.status_code == 404


async def test_list_active_service_only(
    api_client: httpx.AsyncClient,
) -> None:
    delete_response = await api_client.delete("/services/1")
    assert delete_response.status_code == 204

    response = await api_client.get("/services")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 4
    assert all(service["is_active"] for service in data)
    assert all(service["id"] != 1 for service in data)


async def test_list_all_service(
    api_client: httpx.AsyncClient,
) -> None:
    delete_response = await api_client.delete("/services/1")
    assert delete_response.status_code == 204

    response = await api_client.get("/services", params={"active_only": "false"})

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 5
    google = next(service for service in data if service["id"] == 1)
    assert google["is_active"] is False


async def test_reactive_service(
    api_client: httpx.AsyncClient,
) -> None:
    delete_response = await api_client.delete("/services/1")
    assert delete_response.status_code == 204

    response = await api_client.post("/services/1/reactivate")

    assert response.status_code == 200
    assert response.json()["is_active"] is True

    list_response = await api_client.get("/services")
    assert list_response.status_code == 200

    assert len(list_response.json()) == 5


async def test_reactivate_service_not_found(
    api_client: httpx.AsyncClient,
) -> None:
    response = await api_client.post("/services/999/reactivate")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Service not found",
    }
