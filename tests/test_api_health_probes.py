from unittest.mock import AsyncMock, MagicMock

from httpx import AsyncClient
from sqlalchemy.exc import OperationalError


async def test_liveness(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


async def test_readiness(
    api_client: AsyncClient,
    mock_session: MagicMock,
) -> None:
    mock_session.execute = AsyncMock()

    response = await api_client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}

    mock_session.execute.assert_awaited_once()

    statement = mock_session.execute.call_args.args[0]

    assert str(statement) == "SELECT 1"


async def test_readiness_database_unavailable(
    api_client: AsyncClient,
    mock_session: MagicMock,
) -> None:
    mock_session.execute = AsyncMock(
        side_effect=OperationalError(
            "SELECT 1",
            {},
            Exception("Database unavailable"),
        )
    )

    response = await api_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


async def test_liveness_does_not_query_database(
    api_client: AsyncClient,
    mock_session: MagicMock,
) -> None:
    mock_session.execute = AsyncMock(side_effect=RuntimeError("Database unavailable"))

    response = await api_client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}

    mock_session.execute.assert_not_awaited()
