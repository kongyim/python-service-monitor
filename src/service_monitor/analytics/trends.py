from typing import Literal

import pandas as pd

from service_monitor.analytics.metrics import percentile_95

type AggregationFrequency = Literal["h", "D"]


def calculate_trends(
    df: pd.DataFrame,
    *,
    frequency: AggregationFrequency = "D",
) -> pd.DataFrame:
    trends = (
        df.groupby(
            [
                "service_id",
                "service_name",
                pd.Grouper(
                    key="checked_at",
                    freq=frequency,
                ),
            ],
            as_index=True,
        )
        .agg(
            total_checks=("is_healthy", "size"),
            up=("is_healthy", "sum"),
            avg_response_time=("response_time", "mean"),
            max_response_time=("response_time", "max"),
            p95_response_time=("response_time", percentile_95),
        )
        .reset_index()
    )

    trends["down"] = trends["total_checks"] - trends["up"]

    trends["availability"] = trends["up"] / trends["total_checks"] * 100

    return trends[
        [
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
    ].round(
        {
            "availability": 2,
            "avg_response_time": 2,
            "max_response_time": 2,
            "p95_response_time": 2,
        }
    )
