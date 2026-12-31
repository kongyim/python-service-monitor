import asyncio
from datetime import datetime

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.analytics.dataframe import build_dataframe
from service_monitor.analytics.metrics import calculate_service_metrics
from service_monitor.analytics.trends import (
    AggregationFrequency,
    calculate_trends,
)
from service_monitor.protocols import AnalyticsRepository


class AnalyticsService:
    def __init__(
        self,
        repository: AnalyticsRepository,
        session: AsyncSession,
    ) -> None:
        self._repository = repository
        self._session = session

    async def _load_dataframe(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
        service_id: int | None = None,
    ) -> pd.DataFrame:
        async with self._session.begin():
            records = await self._repository.get_records(
                start_at=start_at,
                end_at=end_at,
                service_id=service_id,
            )

        return await asyncio.to_thread(
            build_dataframe,
            records,
        )

    async def get_metrics(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
        service_id: int | None = None,
    ) -> pd.DataFrame:
        df = await self._load_dataframe(
            start_at=start_at,
            end_at=end_at,
            service_id=service_id,
        )

        return await asyncio.to_thread(
            calculate_service_metrics,
            df,
        )

    async def get_trends(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
        service_id: int | None = None,
        frequency: AggregationFrequency = "D",
    ) -> pd.DataFrame:
        df = await self._load_dataframe(
            start_at=start_at,
            end_at=end_at,
            service_id=service_id,
        )

        return await asyncio.to_thread(
            calculate_trends,
            df,
            frequency=frequency,
        )
