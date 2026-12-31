from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.analytics.models import AnalyticsRecord
from service_monitor.db.models import CheckResultORM, ServiceORM


class SqlAlchemyAnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_records(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
        service_id: int | None = None,
    ) -> list[AnalyticsRecord]:
        if start_at >= end_at:
            raise ValueError("start_at must be earlier than end_at")

        statement = (
            select(
                CheckResultORM.service_id,
                ServiceORM.name,
                CheckResultORM.status_code,
                CheckResultORM.response_time,
                CheckResultORM.checked_at,
            )
            .join(
                ServiceORM,
                ServiceORM.id == CheckResultORM.service_id,
            )
            .where(
                CheckResultORM.checked_at >= start_at,
                CheckResultORM.checked_at < end_at,
            )
            .order_by(
                CheckResultORM.checked_at,
                CheckResultORM.id,
            )
        )

        if service_id is not None:
            statement = statement.where(CheckResultORM.service_id == service_id)

        result = await self._session.execute(statement)

        return [AnalyticsRecord(*row) for row in result]
