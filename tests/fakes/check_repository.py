from datetime import datetime

from service_monitor.models import (
    CheckRun,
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
