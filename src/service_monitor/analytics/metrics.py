from __future__ import annotations

import pandas as pd


def percentile_95(values: pd.Series[float]) -> float:
    return float(values.quantile(0.95))


def percentile_99(values: pd.Series[float]) -> float:
    return float(values.quantile(0.99))


def calculate_service_metrics(
    df: pd.DataFrame,
) -> pd.DataFrame:
    metrics = df.groupby(
        ["service_id", "service_name"],
        as_index=False,
    ).agg(
        total_checks=("is_healthy", "size"),
        up=("is_healthy", "sum"),
        avg_response_time=("response_time", "mean"),
        min_response_time=("response_time", "min"),
        max_response_time=("response_time", "max"),
        p50_response_time=("response_time", "median"),
        p95_response_time=("response_time", percentile_95),
        p99_response_time=("response_time", percentile_99),
    )

    metrics["down"] = metrics["total_checks"] - metrics["up"]

    metrics["availability"] = metrics["up"] / metrics["total_checks"] * 100

    return metrics[
        [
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
    ].round(2)
