from datetime import UTC, datetime, timedelta, timezone

import pandas as pd
import pytest

from service_monitor.analytics.dataframe import build_dataframe
from service_monitor.analytics.models import AnalyticsRecord
from service_monitor.analytics.trends import calculate_trends


def make_record(
    checked_at: datetime,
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
        checked_at=checked_at,
    )


def test_daily_trends() -> None:
    records = [
        make_record(
            datetime(2026, 12, 30, 10, tzinfo=UTC),
            response_time=100.0,
        ),
        make_record(
            datetime(2026, 12, 30, 15, tzinfo=UTC),
            status_code=503,
            response_time=300.0,
        ),
        make_record(
            datetime(2026, 12, 31, 10, tzinfo=UTC),
            response_time=200.0,
        ),
    ]

    trends = calculate_trends(
        build_dataframe(records),
        frequency="D",
    )

    assert len(trends) == 2

    first = trends.iloc[0]
    second = trends.iloc[1]

    assert first["total_checks"] == 2
    assert first["up"] == 1
    assert first["down"] == 1
    assert first["availability"] == pytest.approx(50.0)
    assert first["avg_response_time"] == pytest.approx(200.0)
    assert first["max_response_time"] == pytest.approx(300.0)
    assert first["p95_response_time"] == pytest.approx(290.0)

    assert second["total_checks"] == 1
    assert second["availability"] == pytest.approx(100.0)


def test_hourly_trends() -> None:
    records = [
        make_record(
            datetime(2026, 12, 31, 10, 5, tzinfo=UTC),
        ),
        make_record(
            datetime(2026, 12, 31, 10, 55, tzinfo=UTC),
        ),
        make_record(
            datetime(2026, 12, 31, 11, 0, tzinfo=UTC),
            status_code=503,
        ),
    ]

    trends = calculate_trends(
        build_dataframe(records),
        frequency="h",
    )

    assert len(trends) == 2

    first = trends.iloc[0]
    second = trends.iloc[1]

    assert first["checked_at"] == pd.Timestamp("2026-12-31T10:00:00Z")
    assert first["total_checks"] == 2
    assert first["availability"] == pytest.approx(100.0)

    assert second["checked_at"] == pd.Timestamp("2026-12-31T11:00:00Z")
    assert second["total_checks"] == 1
    assert second["availability"] == pytest.approx(0.0)


def test_trends_multiple_services() -> None:
    checked_at = datetime(2026, 12, 31, 10, tzinfo=UTC)

    records = [
        make_record(checked_at),
        make_record(
            checked_at,
            service_id=2,
            service_name="GitHub",
            status_code=503,
        ),
    ]

    trends = calculate_trends(build_dataframe(records))

    assert len(trends) == 2

    google = trends.loc[trends["service_id"] == 1].iloc[0]
    github = trends.loc[trends["service_id"] == 2].iloc[0]

    assert google["availability"] == pytest.approx(100.0)
    assert github["availability"] == pytest.approx(0.0)


def test_trends_utc_day_boundary() -> None:
    hong_kong_timezone = timezone(timedelta(hours=8))

    records = [
        make_record(
            datetime(
                2026,
                12,
                31,
                7,
                59,
                tzinfo=hong_kong_timezone,
            ),
        ),
        make_record(
            datetime(
                2026,
                12,
                31,
                8,
                0,
                tzinfo=hong_kong_timezone,
            ),
        ),
    ]

    trends = calculate_trends(
        build_dataframe(records),
        frequency="D",
    )

    assert len(trends) == 2

    assert trends["checked_at"].tolist() == [
        pd.Timestamp("2026-12-30T00:00:00Z"),
        pd.Timestamp("2026-12-31T00:00:00Z"),
    ]


def test_trends_missing_time_buckets() -> None:
    records = [
        make_record(
            datetime(2026, 12, 31, 10, tzinfo=UTC),
        ),
        make_record(
            datetime(2026, 12, 31, 13, tzinfo=UTC),
        ),
    ]

    trends = calculate_trends(
        build_dataframe(records),
        frequency="h",
    )

    assert len(trends) == 2

    assert trends["checked_at"].tolist() == [
        pd.Timestamp("2026-12-31T10:00:00Z"),
        pd.Timestamp("2026-12-31T13:00:00Z"),
    ]


def test_trends_empty_dataframe() -> None:
    trends = calculate_trends(build_dataframe([]))

    assert trends.empty

    assert trends.columns.tolist() == [
        "service_id",
        "service_name",
        "checked_at",
        "total_checks",
        "up",
        "down",
        "availability",
        "avg_response_time",
        "max_response_time",
        "p95_response_time",
    ]
