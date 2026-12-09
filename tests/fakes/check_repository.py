from datetime import datetime

from service_monitor.models import (
    CheckRun,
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
