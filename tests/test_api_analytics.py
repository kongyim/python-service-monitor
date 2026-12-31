import codecs
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient

START_AT = datetime(2026, 12, 30, tzinfo=UTC)
END_AT = datetime(2027, 1, 1, tzinfo=UTC)

QUERY_PARAMS = {
    "start_at": START_AT.isoformat(),
    "end_at": END_AT.isoformat(),
}


async def test_get_analytics_metrics(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/metrics",
        params=QUERY_PARAMS,
    )

    assert response.status_code == 200

    assert response.json() == [
        {
            "service_id": 1,
            "service_name": "Google",
            "total_checks": 2,
            "up": 1,
            "down": 1,
            "availability": 50.0,
            "avg_response_time": 200.0,
            "min_response_time": 100.0,
            "max_response_time": 300.0,
            "p50_response_time": 200.0,
            "p95_response_time": 290.0,
            "p99_response_time": 298.0,
        }
    ]


async def test_metrics_service_filter(
    api_client: AsyncClient,
    mock_analytics_repository: AsyncMock,
) -> None:
    response = await api_client.get(
        "/analytics/metrics",
        params={
            **QUERY_PARAMS,
            "service_id": "1",
        },
    )

    assert response.status_code == 200

    mock_analytics_repository.get_records.assert_awaited_once_with(
        start_at=START_AT,
        end_at=END_AT,
        service_id=1,
    )


async def test_get_daily_trends(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/trends",
        params=QUERY_PARAMS,
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1

    row = data[0]

    assert row["service_id"] == 1
    assert row["total_checks"] == 2
    assert row["up"] == 1
    assert row["down"] == 1
    assert row["availability"] == 50.0
    assert row["avg_response_time"] == 200.0

    assert datetime.fromisoformat(row["checked_at"]) == START_AT


async def test_get_hourly_trends(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/trends",
        params={
            **QUERY_PARAMS,
            "frequency": "h",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2

    assert data[0]["total_checks"] == 1
    assert data[0]["availability"] == 100.0

    assert data[1]["total_checks"] == 1
    assert data[1]["availability"] == 0.0


@pytest.mark.parametrize(
    ("report", "filename", "expected_rows"),
    [
        ("metrics", "service_metrics.csv", 1),
        ("daily", "daily_trends.csv", 1),
        ("hourly", "hourly_trends.csv", 2),
    ],
)
async def test_export_analytics_csv(
    api_client: AsyncClient,
    report: str,
    filename: str,
    expected_rows: int,
) -> None:
    response = await api_client.get(
        "/analytics/export",
        params={
            **QUERY_PARAMS,
            "report": report,
        },
    )

    assert response.status_code == 200

    assert response.headers["content-type"].startswith("text/csv")

    assert response.headers["content-disposition"] == (
        f'attachment; filename="{filename}"'
    )

    assert response.content.startswith(codecs.BOM_UTF8)

    content = response.content.decode("utf-8-sig")
    lines = content.splitlines()

    assert len(lines) == expected_rows + 1
    assert "service_id" in lines[0]
    assert "availability" in lines[0]
    assert "Google" in lines[1]


@pytest.mark.parametrize(
    "endpoint",
    [
        "/analytics/metrics",
        "/analytics/trends",
    ],
)
async def test_analytics_empty_results(
    api_client: AsyncClient,
    mock_analytics_repository: AsyncMock,
    endpoint: str,
) -> None:
    mock_analytics_repository.get_records.return_value = []

    response = await api_client.get(
        endpoint,
        params=QUERY_PARAMS,
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "report",
    ["metrics", "daily", "hourly"],
)
async def test_export_empty_results(
    api_client: AsyncClient,
    mock_analytics_repository: AsyncMock,
    report: str,
) -> None:
    mock_analytics_repository.get_records.return_value = []

    response = await api_client.get(
        "/analytics/export",
        params={
            **QUERY_PARAMS,
            "report": report,
        },
    )

    assert response.status_code == 200

    content = response.content.decode("utf-8-sig")
    lines = content.splitlines()

    assert len(lines) == 1
    assert "service_id" in lines[0]
    assert "availability" in lines[0]


@pytest.mark.parametrize(
    "endpoint",
    [
        "/analytics/metrics",
        "/analytics/trends",
        "/analytics/export",
    ],
)
async def test_analytics_missing_date_parameters(
    api_client: AsyncClient,
    endpoint: str,
) -> None:
    response = await api_client.get(endpoint)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {
            "start_at": "2027-01-01T00:00:00Z",
            "end_at": "2026-12-30T00:00:00Z",
        },
        {
            "start_at": "2026-12-30T00:00:00Z",
            "end_at": "2026-12-30T00:00:00Z",
        },
        {
            "start_at": "2026-01-01T00:00:00Z",
            "end_at": "2027-01-01T00:00:00Z",
        },
        {
            "start_at": "2026-12-30T00:00:00",
            "end_at": "2027-01-01T00:00:00Z",
        },
        {
            **QUERY_PARAMS,
            "service_id": "0",
        },
        {
            **QUERY_PARAMS,
            "service_id": "-1",
        },
        {
            **QUERY_PARAMS,
            "unexpected": "value",
        },
    ],
)
async def test_analytics_invalid_query(
    api_client: AsyncClient,
    mock_analytics_repository: AsyncMock,
    params: dict[str, str],
) -> None:
    response = await api_client.get(
        "/analytics/metrics",
        params=params,
    )

    assert response.status_code == 422

    mock_analytics_repository.get_records.assert_not_awaited()


async def test_invalid_trends_frequency(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/trends",
        params={
            **QUERY_PARAMS,
            "frequency": "weekly",
        },
    )

    assert response.status_code == 422


async def test_invalid_export_report(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/export",
        params={
            **QUERY_PARAMS,
            "report": "pdf",
        },
    )

    assert response.status_code == 422


async def test_analytics_maximum_date_range(
    api_client: AsyncClient,
) -> None:
    response = await api_client.get(
        "/analytics/metrics",
        params={
            "start_at": "2026-10-01T00:00:00Z",
            "end_at": "2026-12-30T00:00:00Z",
        },
    )

    assert response.status_code == 200
