from datetime import UTC, datetime

import pandas as pd

from service_monitor.analytics.dataframe import (
    ANALYTICS_COLUMNS,
    build_dataframe,
)
from service_monitor.analytics.models import AnalyticsRecord


def test_build_dataframe() -> None:
    checked_at = datetime(2026, 12, 31, 10, tzinfo=UTC)

    records = [
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=200,
            response_time=120.0,
            checked_at=checked_at,
        ),
        AnalyticsRecord(
            service_id=2,
            service_name="GitHub",
            status_code=503,
            response_time=250.0,
            checked_at=checked_at,
        ),
    ]

    df = build_dataframe(records)

    assert df.shape == (2, 7)
    assert df.columns.tolist() == ANALYTICS_COLUMNS
    assert df["service_id"].tolist() == [1, 2]
    assert df["service_name"].tolist() == ["Google", "GitHub"]
    assert df["status_code"].tolist() == [200, 503]
    assert df["status"].tolist() == ["UP", "DOWN"]
    assert df["is_healthy"].tolist() == [True, False]
    assert df["response_time"].tolist() == [120.0, 250.0]


def test_build_dataframe_with_missing_status_code() -> None:
    records = [
        AnalyticsRecord(
            service_id=1,
            service_name="Timeout Test",
            status_code=None,
            response_time=5000.0,
            checked_at=datetime.now(UTC),
        ),
    ]

    df = build_dataframe(records)

    assert df["status_code"].isna().all()
    assert str(df["status_code"].dtype) == "Int64"
    assert df["status"].tolist() == ["DOWN"]
    assert df["is_healthy"].tolist() == [False]


def test_build_dataframe_dtypes() -> None:
    df = build_dataframe([])

    assert str(df["service_id"].dtype) == "int64"
    assert str(df["service_name"].dtype) == "string"
    assert str(df["status_code"].dtype) == "Int64"
    assert str(df["status"].dtype) == "string"
    assert str(df["is_healthy"].dtype) == "bool"
    assert str(df["response_time"].dtype) == "float64"

    datetime_dtype = df["checked_at"].dtype

    assert isinstance(datetime_dtype, pd.DatetimeTZDtype)
    assert str(datetime_dtype.tz) == "UTC"


def test_build_empty_dataframe() -> None:
    df = build_dataframe([])

    assert df.empty
    assert df.shape == (0, 7)
    assert df.columns.tolist() == ANALYTICS_COLUMNS


def test_build_dataframe_preserves_timestamp() -> None:
    checked_at = datetime(2026, 12, 31, 10, tzinfo=UTC)

    records = [
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=200,
            response_time=100.0,
            checked_at=checked_at,
        ),
    ]

    df = build_dataframe(records)

    assert df["checked_at"].tolist() == [pd.Timestamp(checked_at)]
