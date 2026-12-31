from datetime import datetime
from statistics import mean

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


class FakeCheckRepository:
    def __init__(self) -> None:
        self.runs: list[CheckRun] = []

        self.results_by_run: dict[
            int,
            list[ServiceCheckResult],
        ] = {}

        self._next_id = 1

        self._next_result_id = 1

        self.historical_results_by_run: dict[
            int,
            list[HistoricalCheckResult],
        ] = {}

    async def create_run(
        self,
        *,
        started_at: datetime,
        completed_at: datetime,
        results: list[ServiceCheckResult],
    ) -> CheckRun:
        total = len(results)

        up = sum(1 for item in results if item.result.is_healthy)

        run = CheckRun(
            id=self._next_id,
            started_at=started_at,
            completed_at=completed_at,
            total=total,
            up=up,
            down=total - up,
        )

        self.runs.append(run)

        self.results_by_run[run.id] = list(results)

        self._next_id += 1

        historical_results: list[HistoricalCheckResult] = []

        for item in results:
            historical_results.append(
                HistoricalCheckResult(
                    id=self._next_result_id,
                    service_id=item.service_id,
                    service_name=item.result.name,
                    service_url=item.result.url,
                    status_code=item.result.status_code,
                    response_time=item.result.response_time,
                    error=item.result.error,
                    checked_at=completed_at,
                )
            )

            self._next_result_id += 1

        self.historical_results_by_run[run.id] = historical_results

        return run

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

        ordered_runs = sorted(
            self.runs,
            key=lambda run: run.id,
            reverse=True,
        )

        return Page(
            items=ordered_runs[offset : offset + limit],
            total=len(ordered_runs),
            offset=offset,
            limit=limit,
        )

    async def get_run_by_id(
        self,
        run_id: int,
    ) -> CheckRunDetail | None:
        run = next(
            (item for item in self.runs if item.id == run_id),
            None,
        )

        if run is None:
            return None

        return CheckRunDetail(
            run=run,
            results=list(self.historical_results_by_run[run_id]),
        )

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

        records = [
            record
            for results in self.historical_results_by_run.values()
            for record in results
            if record.service_id == service_id
        ]

        if filters.status is not None:
            records = [record for record in records if record.status == filters.status]

        if filters.start_at is not None:
            records = [
                record for record in records if record.checked_at >= filters.start_at
            ]

        if filters.end_at is not None:
            records = [
                record for record in records if record.checked_at < filters.end_at
            ]

        records.sort(
            key=lambda record: (
                record.checked_at,
                record.id,
            ),
            reverse=True,
        )

        return Page(
            items=records[offset : offset + limit],
            total=len(records),
            offset=offset,
            limit=limit,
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

        records = [
            record
            for results in self.historical_results_by_run.values()
            for record in results
            if record.service_id == service_id
        ]

        if filters.start_at is not None:
            records = [
                record for record in records if record.checked_at >= filters.start_at
            ]

        if filters.end_at is not None:
            records = [
                record for record in records if record.checked_at < filters.end_at
            ]

        durations = [record.response_time for record in records]

        healthy_durations = [
            record.response_time for record in records if record.is_healthy
        ]

        total = len(records)
        up = len(healthy_durations)

        return ServiceStats(
            service_id=service_id,
            total_checks=total,
            up=up,
            down=total - up,
            avg_response_time=(mean(durations) if durations else None),
            min_response_time=min(
                durations,
                default=None,
            ),
            max_response_time=max(
                durations,
                default=None,
            ),
            avg_healthy_response_time=(
                mean(healthy_durations) if healthy_durations else None
            ),
        )

    async def get_latest_statuses(
        self,
        service_ids: list[int],
    ) -> dict[int, ServiceStatus]:
        if not service_ids:
            return {}

        requested_ids = set(service_ids)

        latest_records: dict[
            int,
            HistoricalCheckResult,
        ] = {}

        for records in self.historical_results_by_run.values():
            for record in records:
                if record.service_id not in requested_ids:
                    continue

                previous = latest_records.get(record.service_id)

                if previous is None or (
                    record.checked_at,
                    record.id,
                ) > (
                    previous.checked_at,
                    previous.id,
                ):
                    latest_records[record.service_id] = record

        return {
            service_id: record.status for service_id, record in latest_records.items()
        }
