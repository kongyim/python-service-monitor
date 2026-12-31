from datetime import datetime

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.sql.elements import ColumnElement

from service_monitor.db.models import (
    CheckResultORM,
    CheckRunORM,
)
from service_monitor.models import (
    CheckHistoryFilter,
    CheckRun,
    CheckRunDetail,
    HistoricalCheckResult,
    Page,
    ServiceCheckResult,
    ServiceStats,
    ServiceStatus,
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

    @staticmethod
    def _to_result_domain(
        record: CheckResultORM,
    ) -> HistoricalCheckResult:

        return HistoricalCheckResult(
            id=record.id,
            service_id=record.service_id,
            service_name=record.service.name,
            service_url=record.service.url,
            status_code=record.status_code,
            response_time=record.response_time,
            error=record.error,
            checked_at=record.checked_at,
        )

    async def get_run_by_id(
        self,
        run_id: int,
    ) -> CheckRunDetail | None:
        statement = (
            select(CheckRunORM)
            .where(CheckRunORM.id == run_id)
            .options(
                selectinload(CheckRunORM.results).joinedload(CheckResultORM.service)
            )
        )
        result = await self._session.scalars(statement)

        run = result.one_or_none()

        if run is None:
            return None

        ordered_results = sorted(
            run.results,
            key=lambda record: record.id,
        )

        return CheckRunDetail(
            run=self._to_domain(run),
            results=[self._to_result_domain(record) for record in ordered_results],
        )

    @staticmethod
    def _build_history_conditions(
        service_id: int,
        filters: CheckHistoryFilter,
    ) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = [
            CheckResultORM.service_id == service_id
        ]

        if filters.status == ServiceStatus.UP:
            conditions.append(SqlAlchemyCheckRepository._healthy_condition())

        elif filters.status == ServiceStatus.DOWN:
            conditions.append(
                or_(
                    CheckResultORM.status_code.is_(None),
                    CheckResultORM.status_code < 200,
                    CheckResultORM.status_code >= 300,
                )
            )

        if filters.start_at is not None:
            conditions.append(CheckResultORM.checked_at >= filters.start_at)

        if filters.end_at is not None:
            conditions.append(CheckResultORM.checked_at < filters.end_at)

        return conditions

    async def get_service_checks(
        self,
        service_id: int,
        *,
        filters: CheckHistoryFilter,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[HistoricalCheckResult]:
        if offset < 0:
            raise ValueError("offset must be non-negative")

        if limit < 1:
            raise ValueError("limit must be at least 1")

        conditions = self._build_history_conditions(
            service_id,
            filters,
        )

        count_statement = (
            select(func.count()).select_from(CheckResultORM).where(*conditions)
        )

        total = await self._session.scalar(count_statement)

        statement = (
            select(CheckResultORM)
            .options(joinedload(CheckResultORM.service))
            .where(*conditions)
            .order_by(
                CheckResultORM.checked_at.desc(),
                CheckResultORM.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        )

        result = await self._session.scalars(statement)

        return Page(
            items=[self._to_result_domain(record) for record in result.all()],
            total=total or 0,
            offset=offset,
            limit=limit,
        )

    @staticmethod
    def _healthy_condition() -> ColumnElement[bool]:
        return and_(
            CheckResultORM.status_code >= 200,
            CheckResultORM.status_code < 300,
        )

    async def get_service_stats(
        self,
        service_id: int,
        *,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ) -> ServiceStats:
        filters = CheckHistoryFilter(
            start_at=start_at,
            end_at=end_at,
        )

        conditions = self._build_history_conditions(
            service_id,
            filters,
        )

        healthy_condition = self._healthy_condition()

        statement = (
            select(
                func.count().label("total_checks"),
                func.coalesce(
                    func.sum(
                        case(
                            (healthy_condition, 1),
                            else_=0,
                        )
                    ),
                    0,
                ).label("up"),
                func.avg(CheckResultORM.response_time).label("avg_response_time"),
                func.min(CheckResultORM.response_time).label("min_response_time"),
                func.max(CheckResultORM.response_time).label("max_response_time"),
                func.avg(
                    case(
                        (
                            healthy_condition,
                            CheckResultORM.response_time,
                        ),
                        else_=None,
                    )
                ).label("avg_healthy_response_time"),
            )
            .select_from(CheckResultORM)
            .where(*conditions)
        )

        result = await self._session.execute(statement)

        row = result.one()

        return ServiceStats(
            service_id=service_id,
            total_checks=row.total_checks,
            up=row.up,
            down=row.total_checks - row.up,
            avg_response_time=row.avg_response_time,
            min_response_time=row.min_response_time,
            max_response_time=row.max_response_time,
            avg_healthy_response_time=(row.avg_healthy_response_time),
        )

    async def get_latest_statuses(
        self,
        service_ids: list[int],
    ) -> dict[int, ServiceStatus]:
        if not service_ids:
            return {}

        ranked_results = (
            select(
                CheckResultORM.service_id,
                case(
                    (
                        self._healthy_condition(),
                        ServiceStatus.UP.value,
                    ),
                    else_=ServiceStatus.DOWN.value,
                ).label("status"),
                func.row_number()
                .over(
                    partition_by=CheckResultORM.service_id,
                    order_by=(
                        CheckResultORM.checked_at.desc(),
                        CheckResultORM.id.desc(),
                    ),
                )
                .label("row_number"),
            )
            .where(CheckResultORM.service_id.in_(service_ids))
            .subquery()
        )

        statement = select(
            ranked_results.c.service_id,
            ranked_results.c.status,
        ).where(ranked_results.c.row_number == 1)

        result = await self._session.execute(statement)

        return {
            service_id: ServiceStatus(status) for service_id, status in result.all()
        }
