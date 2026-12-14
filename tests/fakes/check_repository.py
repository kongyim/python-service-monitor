from datetime import datetime

from service_monitor.models import (
    CheckRun,
    CheckRunDetail,
    HistoricalCheckResult,
    Page,
    ServiceCheckResult,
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

        self.results_by_run[run.id] = list(results)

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
