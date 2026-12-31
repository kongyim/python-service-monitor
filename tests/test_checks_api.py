import logging
from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx
import pytest

from service_monitor.application.coordinator import (
    MonitoringCoordinator,
)
from service_monitor.application.errors import (
    MonitoringBusyError,
    MonitoringShuttingDownError,
)
from service_monitor.logging_context import (
    get_correlation_id,
    get_request_id,
    get_trigger,
)
from service_monitor.logging_filters import ContextFilter
from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
)
from tests.fakes.check_repository import (
    FakeCheckRepository,
)


@pytest.fixture
def contextual_caplog(
    caplog: pytest.LogCaptureFixture,
) -> Iterator[pytest.LogCaptureFixture]:
    context_filter = ContextFilter()

    caplog.handler.addFilter(context_filter)

    caplog.set_level(
        logging.INFO,
        logger="service_monitor",
    )

    try:
        yield caplog

    finally:
        caplog.handler.removeFilter(context_filter)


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


def get_monitoring_events(
    caplog: pytest.LogCaptureFixture,
) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if str(vars(record).get("event", "")).startswith("monitoring.")
    ]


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


async def test_manual_monitoring_context(
    api_client: httpx.AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    response = await api_client.post(
        "/checks",
        json={"max_concurrency": 3},
        headers={"X-Request-ID": "manual-001"},
    )

    assert response.status_code == 200

    records = get_monitoring_events(
        contextual_caplog,
    )

    started, completed, *status_changes = records

    assert [vars(record)["event"] for record in (started, completed)] == [
        "monitoring.started",
        "monitoring.completed",
    ]

    assert len(status_changes) == response.json()["down"]
    for record in status_changes:
        assert vars(record)["event"] == "monitoring.status_changed"
        assert vars(record)["event_type"] == "INITIAL_FAILURE"
        assert vars(record)["run_id"] == response.json()["run_id"]

    correlation_id = vars(started)["correlation_id"]

    assert UUID(correlation_id).version == 4

    for record in records:
        fields = vars(record)

        assert fields["request_id"] == "manual-001"
        assert fields["correlation_id"] == correlation_id
        assert fields["trigger"] == "manual"

    assert vars(completed)["run_id"] == response.json()["run_id"]

    assert "run_id" not in vars(started)

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_manual_runs_generate_unique_correlation_ids(
    api_client: httpx.AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    for _ in range(2):
        response = await api_client.post(
            "/checks",
            json={"max_concurrency": 3},
            headers={"X-Request-ID": "same-request-id"},
        )

        assert response.status_code == 200

    started_records = [
        record
        for record in get_monitoring_events(
            contextual_caplog,
        )
        if vars(record)["event"] == "monitoring.started"
    ]

    assert len(started_records) == 2

    first_id = vars(started_records[0])["correlation_id"]
    second_id = vars(started_records[1])["correlation_id"]

    assert UUID(first_id).version == 4
    assert UUID(second_id).version == 4

    assert first_id != second_id

    assert all(
        vars(record)["request_id"] == "same-request-id" for record in started_records
    )


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (
            MonitoringBusyError("A monitoring run is already in progress"),
            409,
        ),
        (
            MonitoringShuttingDownError("Monitoring is shutting down"),
            503,
        ),
    ],
)
async def test_manual_rejection_contains_context(
    api_client: httpx.AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
    error: Exception,
    expected_status: int,
) -> None:
    with patch.object(
        MonitoringCoordinator,
        "run",
        new_callable=AsyncMock,
    ) as mock_run:
        mock_run.side_effect = error

        response = await api_client.post(
            "/checks",
            json={"max_concurrency": 3},
            headers={"X-Request-ID": "rejected-001"},
        )

    assert response.status_code == expected_status
    assert response.json()["detail"] == str(error)

    mock_run.assert_awaited_once()

    records = get_monitoring_events(
        contextual_caplog,
    )

    assert len(records) == 1

    record = records[0]
    fields = vars(record)

    assert fields["event"] == "monitoring.skipped"
    assert fields["request_id"] == "rejected-001"
    assert fields["trigger"] == "manual"

    assert UUID(fields["correlation_id"]).version == 4

    assert record.levelno == logging.INFO
    assert record.exc_info is None

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None


async def test_manual_failure_contains_context(
    api_client: httpx.AsyncClient,
    contextual_caplog: pytest.LogCaptureFixture,
) -> None:
    with patch.object(
        MonitoringCoordinator,
        "run",
        new_callable=AsyncMock,
    ) as mock_run:
        mock_run.side_effect = RuntimeError("Database connection failed")

        with pytest.raises(
            RuntimeError,
            match="Database connection failed",
        ):
            await api_client.post(
                "/checks",
                json={"max_concurrency": 3},
                headers={"X-Request-ID": "failed-001"},
            )

    records = get_monitoring_events(
        contextual_caplog,
    )

    assert len(records) == 1

    failed = records[0]
    fields = vars(failed)

    assert fields["event"] == "monitoring.failed"
    assert fields["request_id"] == "failed-001"
    assert fields["trigger"] == "manual"

    assert UUID(fields["correlation_id"]).version == 4

    assert failed.levelno == logging.ERROR
    assert failed.exc_info is not None
    assert failed.exc_info[0] is RuntimeError

    http_failures = [
        record
        for record in contextual_caplog.records
        if (vars(record).get("event") == "http.request.failed")
    ]

    assert len(http_failures) == 1

    http_failed = vars(http_failures[0])

    assert http_failed["request_id"] == "failed-001"

    assert "correlation_id" not in http_failed
    assert "trigger" not in http_failed

    assert get_request_id() is None
    assert get_correlation_id() is None
    assert get_trigger() is None
