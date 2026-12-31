from datetime import datetime
from typing import Protocol

from service_monitor.analytics.models import AnalyticsRecord
from service_monitor.models import (
    CheckHistoryFilter,
    CheckResult,
    CheckRun,
    CheckRunDetail,
    HistoricalCheckResult,
    Page,
    Service,
    ServiceCheckResult,
    ServiceConfig,
    ServiceStats,
    ServiceStatus,
)


class ServiceChecker(Protocol):
    async def check(self, service: ServiceConfig) -> CheckResult: ...


class ServiceRepository(Protocol):
    async def get_all(
        self,
        *,
        active_only: bool = True,
    ) -> list[Service]: ...

    async def get_by_id(
        self,
        service_id: int,
    ) -> Service | None: ...

    async def get_by_name(
        self,
        name: str,
    ) -> Service | None: ...

    async def create(
        self,
        name: str,
        url: str,
    ) -> Service: ...

    async def update(
        self,
        service_id: int,
        *,
        name: str | None = None,
        url: str | None = None,
        is_active: bool | None = None,
    ) -> Service | None: ...


class CheckRepository(Protocol):
    async def create_run(
        self,
        *,
        started_at: datetime,
        completed_at: datetime,
        results: list[ServiceCheckResult],
    ) -> CheckRun: ...

    async def get_runs(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[CheckRun]: ...

    async def get_run_by_id(
        self,
        run_id: int,
    ) -> CheckRunDetail | None: ...

    async def get_service_checks(
        self,
        service_id: int,
        *,
        filters: CheckHistoryFilter,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[HistoricalCheckResult]: ...

    async def get_service_stats(
        self,
        service_id: int,
        *,
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ) -> ServiceStats: ...

    async def get_latest_statuses(
        self,
        service_ids: list[int],
    ) -> dict[int, ServiceStatus]: ...


class AnalyticsRepository(Protocol):
    async def get_records(
        self,
        *,
        start_at: datetime,
        end_at: datetime,
        service_id: int | None = None,
    ) -> list[AnalyticsRecord]: ...
