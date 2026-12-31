from datetime import UTC, datetime

import pytest

from service_monitor.analytics.dataframe import build_dataframe
from service_monitor.analytics.metrics import calculate_service_metrics
from service_monitor.analytics.models import AnalyticsRecord


def make_record(
    *,
    service_id: int = 1,
    service_name: str = "Google",
    status_code: int | None = 200,
    response_time: float = 100.0,
) -> AnalyticsRecord:
    return AnalyticsRecord(
        service_id=service_id,
        service_name=service_name,
        status_code=status_code,
        response_time=response_time,
        checked_at=datetime(2026, 12, 31, 10, tzinfo=UTC),
    )


def test_calculate_service_metrics() -> None:
    records = [
        make_record(response_time=100.0),
        make_record(response_time=200.0),
        make_record(response_time=300.0),
        make_record(
            status_code=503,
            response_time=400.0,
        ),
        make_record(
            status_code=None,
            response_time=500.0,
        ),
    ]

    df = build_dataframe(records)
    metrics = calculate_service_metrics(df)

    assert len(metrics) == 1

    row = metrics.iloc[0]

    assert row["service_id"] == 1
    assert row["service_name"] == "Google"
    assert row["total_checks"] == 5
    assert row["up"] == 3
    assert row["down"] == 2
    assert row["availability"] == pytest.approx(60.0)
    assert row["avg_response_time"] == pytest.approx(300.0)
    assert row["min_response_time"] == pytest.approx(100.0)
    assert row["max_response_time"] == pytest.approx(500.0)
    assert row["p50_response_time"] == pytest.approx(300.0)
    assert row["p95_response_time"] == pytest.approx(480.0)
    assert row["p99_response_time"] == pytest.approx(496.0)


def test_calculate_metrics_for_multiple_services() -> None:
    records = [
        make_record(),
        make_record(),
        make_record(
            service_id=2,
            service_name="GitHub",
            status_code=503,
        ),
    ]

    metrics = calculate_service_metrics(build_dataframe(records))

    assert len(metrics) == 2

    google = metrics.loc[metrics["service_id"] == 1].iloc[0]
    github = metrics.loc[metrics["service_id"] == 2].iloc[0]

    assert google["total_checks"] == 2
    assert google["availability"] == pytest.approx(100.0)

    assert github["total_checks"] == 1
    assert github["availability"] == pytest.approx(0.0)


def test_calculate_metrics_all_healthy() -> None:
    records = [
        make_record(),
        make_record(),
    ]

    metrics = calculate_service_metrics(build_dataframe(records))

    row = metrics.iloc[0]

    assert row["up"] == 2
    assert row["down"] == 0
    assert row["availability"] == pytest.approx(100.0)


def test_calculate_metrics_all_failed() -> None:
    records = [
        make_record(status_code=503),
        make_record(status_code=None),
    ]

    metrics = calculate_service_metrics(build_dataframe(records))

    row = metrics.iloc[0]

    assert row["up"] == 0
    assert row["down"] == 2
    assert row["availability"] == pytest.approx(0.0)


def test_calculate_metrics_single_record() -> None:
    records = [
        make_record(response_time=150.0),
    ]

    metrics = calculate_service_metrics(build_dataframe(records))

    row = metrics.iloc[0]

    assert row["total_checks"] == 1
    assert row["avg_response_time"] == pytest.approx(150.0)
    assert row["p50_response_time"] == pytest.approx(150.0)
    assert row["p95_response_time"] == pytest.approx(150.0)
    assert row["p99_response_time"] == pytest.approx(150.0)


def test_calculate_metrics_empty_dataframe() -> None:
    metrics = calculate_service_metrics(build_dataframe([]))

    assert metrics.empty

    assert metrics.columns.tolist() == [
        "service_id",
        "service_name",
        "total_checks",
        "up",
        "down",
        "availability",
        "avg_response_time",
        "min_response_time",
        "max_response_time",
        "p50_response_time",
        "p95_response_time",
        "p99_response_time",
    ]
