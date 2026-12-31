import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path

from service_monitor.analytics.dataframe import build_dataframe
from service_monitor.analytics.export import export_csv
from service_monitor.analytics.metrics import (
    calculate_service_metrics,
)
from service_monitor.analytics.trends import calculate_trends
from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.repositories.analytics import (
    SqlAlchemyAnalyticsRepository,
)
from service_monitor.settings import get_settings


async def main() -> None:
    settings = get_settings()

    engine = create_db_engine(settings.database_url)
    session_factory = create_session_factory(engine)

    try:
        end_at = datetime.now(UTC)
        start_at = end_at - timedelta(days=30)

        async with session_factory() as session:
            repository = SqlAlchemyAnalyticsRepository(session)

            records = await repository.get_records(
                start_at=start_at,
                end_at=end_at,
            )

        df = build_dataframe(records)

        print("\n=== Analytics Data ===")
        print(df.head(10).to_string(index=False))

        print("\n=== Data Types ===")
        print(df.dtypes)

        print("\n=== DataFrame Shape ===")
        print(df.shape)

        print("\n=== Response Time Statistics ===")
        print(df["response_time"].describe())

        metrics = calculate_service_metrics(df)

        print("\n=== Service Performance Metrics ===")
        print(metrics.to_string(index=False))

        daily_trends = calculate_trends(
            df,
            frequency="D",
        )

        print("\n=== Daily Performance Trends ===")
        print(daily_trends.tail(20).to_string(index=False))

        hourly_trends = calculate_trends(
            df,
            frequency="h",
        )

        print("\n=== Hourly Performance Trends ===")
        print(hourly_trends.tail(20).to_string(index=False))

        report_directory = Path("reports")

        exported_files = [
            export_csv(
                metrics,
                report_directory / "service_metrics.csv",
            ),
            export_csv(
                daily_trends,
                report_directory / "daily_trends.csv",
            ),
            export_csv(
                hourly_trends,
                report_directory / "hourly_trends.csv",
            ),
        ]

        print("\n=== Exported Reports ===")

        for path in exported_files:
            print(path.resolve())

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
