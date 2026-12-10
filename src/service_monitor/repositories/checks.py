from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
)
from service_monitor.models import (
    CheckRun,
    Page,
    ServiceCheckResult,
)


class SqlAlchemyCheckRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(run: CheckRunORM) -> CheckRun:
        return CheckRun(
            id=run.id,
            started_at=run.started_at,
            completed_at=run.completed_at,
            total=run.total,
            up=run.up,
            down=run.down,
        )

    async def create_run(
        self,
        *,
        started_at: datetime,
        completed_at: datetime,
        results: list[ServiceCheckResult],
    ) -> CheckRun:
        total = len(results)

        up = sum(1 for item in results if item.result.is_healthy)

        run = CheckRunORM(
            started_at=started_at,
            completed_at=completed_at,
            total=total,
            up=up,
            down=total - up,
        )

        self._session.add(run)

        await self._session.flush()

        records = [
            CheckResultORM(
                service_id=item.service_id,
                check_run_id=run.id,
                status_code=item.result.status_code,
                response_time=item.result.response_time,
                error=item.result.error,
            )
            for item in results
        ]

        self._session.add_all(records)

        await self._session.flush()

        return self._to_domain(run)

    async def get_runs(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[CheckRun]:
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if limit < 1:
            raise ValueError("limit must be at least 1")
        count_statement = select(func.count()).select_from(CheckRunORM)
        total = await self._session.scalar(count_statement)

        statement = (
            select(CheckRunORM)
            .order_by(CheckRunORM.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.scalars(statement)

        items = [self._to_domain(run) for run in result.all()]

        return Page(
            items=items,
            total=total or 0,
            offset=offset,
            limit=limit,
        )
