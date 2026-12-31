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

        return [
            AnalyticsRecord(
                service_id=service_id_value,
                service_name=service_name,
                status_code=status_code,
                response_time=response_time,
                checked_at=checked_at,
            )
            for (
                service_id_value,
                service_name,
                status_code,
                response_time,
                checked_at,
            ) in result.all()
        ]
