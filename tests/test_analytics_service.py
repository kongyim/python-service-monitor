import threading
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pandas as pd
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.analytics.dataframe import build_dataframe
from service_monitor.analytics.metrics import calculate_service_metrics
from service_monitor.analytics.models import AnalyticsRecord
from service_monitor.application.analytics import AnalyticsService
from service_monitor.protocols import AnalyticsRepository

START_AT = datetime(2026, 12, 30, tzinfo=UTC)
END_AT = datetime(2027, 1, 1, tzinfo=UTC)


def make_records() -> list[AnalyticsRecord]:
    return [
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=200,
            response_time=100.0,
            checked_at=START_AT + timedelta(hours=10),
        ),
        AnalyticsRecord(
            service_id=1,
            service_name="Google",
            status_code=503,
            response_time=300.0,
            checked_at=START_AT + timedelta(hours=11),
        ),
    ]


def make_mocks() -> tuple[AsyncMock, MagicMock]:
    repository = AsyncMock(spec_set=AnalyticsRepository)
    repository.get_records.return_value = make_records()

    session = MagicMock(spec_set=AsyncSession)
    session.begin.return_value.__aenter__.return_value = None
    session.begin.return_value.__aexit__.return_value = False

    return repository, session


async def test_get_metrics() -> None:
    repository, session = make_mocks()

    service = AnalyticsService(
        repository=repository,
        session=session,
    )

    metrics = await service.get_metrics(
        start_at=START_AT,
        end_at=END_AT,
    )

    assert len(metrics) == 1

    row = metrics.iloc[0]

    assert row["service_name"] == "Google"
    assert row["total_checks"] == 2
    assert row["up"] == 1
    assert row["down"] == 1
    assert row["availability"] == pytest.approx(50.0)
    assert row["avg_response_time"] == pytest.approx(200.0)

    repository.get_records.assert_awaited_once_with(
        start_at=START_AT,
        end_at=END_AT,
        service_id=None,
    )

    session.begin.assert_called_once()


async def test_get_metrics_with_service_filter() -> None:
    repository, session = make_mocks()

    service = AnalyticsService(repository, session)

    await service.get_metrics(
        start_at=START_AT,
        end_at=END_AT,
        service_id=1,
    )

    repository.get_records.assert_awaited_once_with(
        start_at=START_AT,
        end_at=END_AT,
        service_id=1,
    )


async def test_get_daily_trends() -> None:
    repository, session = make_mocks()

    service = AnalyticsService(repository, session)

    trends = await service.get_trends(
        start_at=START_AT,
        end_at=END_AT,
        frequency="D",
    )

    assert len(trends) == 1
    assert trends.iloc[0]["total_checks"] == 2
    assert trends.iloc[0]["availability"] == pytest.approx(50.0)

    repository.get_records.assert_awaited_once_with(
        start_at=START_AT,
        end_at=END_AT,
        service_id=None,
    )


async def test_get_hourly_trends() -> None:
    repository, session = make_mocks()

    service = AnalyticsService(repository, session)

    trends = await service.get_trends(
        start_at=START_AT,
        end_at=END_AT,
        frequency="h",
        service_id=1,
    )

    assert len(trends) == 2

    assert trends["total_checks"].tolist() == [1, 1]
    assert trends["availability"].tolist() == [100.0, 0.0]

    repository.get_records.assert_awaited_once_with(
        start_at=START_AT,
        end_at=END_AT,
        service_id=1,
    )


async def test_get_metrics_empty_records() -> None:
    repository, session = make_mocks()
    repository.get_records.return_value = []

    service = AnalyticsService(repository, session)

    metrics = await service.get_metrics(
        start_at=START_AT,
        end_at=END_AT,
    )

    assert metrics.empty


async def test_get_trends_empty_records() -> None:
    repository, session = make_mocks()
    repository.get_records.return_value = []

    service = AnalyticsService(repository, session)

    trends = await service.get_trends(
        start_at=START_AT,
        end_at=END_AT,
    )

    assert trends.empty


async def test_repository_error_propagates() -> None:
    repository, session = make_mocks()

    repository.get_records.side_effect = RuntimeError("Database unavailable")

    service = AnalyticsService(repository, session)

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        await service.get_metrics(
            start_at=START_AT,
            end_at=END_AT,
        )

    transaction = session.begin.return_value

    transaction.__aenter__.assert_awaited_once()
    transaction.__aexit__.assert_awaited_once()


async def test_transaction_ends_before_pandas_processing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, session = make_mocks()

    events: list[str] = []
    transaction_active = False
    main_thread_id = threading.get_ident()

    async def enter_transaction() -> None:
        nonlocal transaction_active

        transaction_active = True
        events.append("BEGIN")

    async def exit_transaction(*args: object) -> bool:
        nonlocal transaction_active

        transaction_active = False
        events.append("END")

        return False

    async def load_records(
        **kwargs: object,
    ) -> list[AnalyticsRecord]:
        assert transaction_active

        events.append("LOAD_RECORDS")

        return make_records()

    def build(
        records: list[AnalyticsRecord],
    ) -> pd.DataFrame:
        assert not transaction_active
        assert threading.get_ident() != main_thread_id

        events.append("BUILD_DATAFRAME")

        return build_dataframe(records)

    def calculate(df: pd.DataFrame) -> pd.DataFrame:
        assert not transaction_active
        assert threading.get_ident() != main_thread_id

        events.append("CALCULATE_METRICS")

        return calculate_service_metrics(df)

    transaction = session.begin.return_value

    transaction.__aenter__.side_effect = enter_transaction
    transaction.__aexit__.side_effect = exit_transaction

    repository.get_records.side_effect = load_records

    monkeypatch.setattr(
        "service_monitor.application.analytics.build_dataframe",
        build,
    )

    monkeypatch.setattr(
        "service_monitor.application.analytics.calculate_service_metrics",
        calculate,
    )

    service = AnalyticsService(repository, session)

    metrics = await service.get_metrics(
        start_at=START_AT,
        end_at=END_AT,
    )

    assert len(metrics) == 1

    assert events == [
        "BEGIN",
        "LOAD_RECORDS",
        "END",
        "BUILD_DATAFRAME",
        "CALCULATE_METRICS",
    ]
