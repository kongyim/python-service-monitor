from datetime import datetime

from sqlalchemy import and_, case, func, select
from sqlalchemy.dialects.postgresql import distinct_on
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
from service_monitor.repositories.pagination import paginate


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
            results=[
                CheckResultORM(
                    service_id=item.service_id,
                    status_code=item.result.status_code,
                    response_time=item.result.response_time,
                    error=item.result.error,
                )
                for item in results
            ],
        )
        self._session.add(run)
        await self._session.flush()

        return self._to_domain(run)

    async def get_runs(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[CheckRun]:
        return await paginate(
            self._session,
            select(CheckRunORM).order_by(CheckRunORM.id.desc()),
            self._to_domain,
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
                SqlAlchemyCheckRepository._healthy_condition().is_not(True)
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
        statement = (
            select(CheckResultORM)
            .options(joinedload(CheckResultORM.service))
            .where(*self._build_history_conditions(service_id, filters))
            .order_by(CheckResultORM.checked_at.desc(), CheckResultORM.id.desc())
        )
        return await paginate(
            self._session,
            statement,
            self._to_result_domain,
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
                func.count().filter(healthy_condition).label("up"),
                func.avg(CheckResultORM.response_time).label("avg_response_time"),
                func.min(CheckResultORM.response_time).label("min_response_time"),
                func.max(CheckResultORM.response_time).label("max_response_time"),
                func.avg(CheckResultORM.response_time)
                .filter(healthy_condition)
                .label("avg_healthy_response_time"),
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

        statement = (
            select(
                CheckResultORM.service_id,
                case(
                    (self._healthy_condition(), ServiceStatus.UP.value),
                    else_=ServiceStatus.DOWN.value,
                ),
            )
            .ext(distinct_on(CheckResultORM.service_id))
            .where(CheckResultORM.service_id.in_(service_ids))
            .order_by(
                CheckResultORM.service_id,
                CheckResultORM.checked_at.desc(),
                CheckResultORM.id.desc(),
            )
        )
        result = await self._session.execute(statement)
        return {service_id: ServiceStatus(status) for service_id, status in result}
