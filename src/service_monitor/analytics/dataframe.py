import pandas as pd

from service_monitor.analytics.models import AnalyticsRecord

ANALYTICS_COLUMNS = [
    "service_id",
    "service_name",
    "status_code",
    "status",
    "is_healthy",
    "response_time",
    "checked_at",
]


def build_dataframe(
    records: list[AnalyticsRecord],
) -> pd.DataFrame:
    rows = [
        {
            "service_id": record.service_id,
            "service_name": record.service_name,
            "status_code": record.status_code,
            "status": record.status.value,
            "is_healthy": record.is_healthy,
            "response_time": record.response_time,
            "checked_at": record.checked_at,
        }
        for record in records
    ]

    df = pd.DataFrame(
        rows,
        columns=ANALYTICS_COLUMNS,
    )

    df = df.astype(
        {
            "service_id": "int64",
            "service_name": "string",
            "status_code": "Int64",
            "status": "string",
            "is_healthy": "bool",
            "response_time": "float64",
        }
    )

    df["checked_at"] = pd.to_datetime(
        df["checked_at"],
        utc=True,
    )

    return df
