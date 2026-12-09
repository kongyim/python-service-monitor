import asyncio
from datetime import UTC, datetime, timedelta

from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.models import (
    CheckResult,
    ServiceCheckResult,
)
from service_monitor.repositories.checks import (
    SqlAlchemyCheckRepository,
)
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


async def async_main() -> None:
    engine = create_db_engine(get_settings().database_url, echo=True)

    session_factory = create_session_factory(engine)

    try:
        async with session_factory.begin() as session:
            service_repository = SqlAlchemyServiceRepository(session)
            check_repository = SqlAlchemyCheckRepository(session)
            services = await service_repository.get_all(
                active_only=True,
            )
            completed_at = datetime.now(UTC)

            started_at = completed_at - timedelta(
                milliseconds=200,
            )

            results = [
                ServiceCheckResult(
                    service_id=service.id,
                    result=CheckResult(
                        name=service.name,
                        url=service.url,
                        status_code=200,
                        response_time=200.0,
                        error=None,
                    ),
                )
                for service in services
            ]

            run = await check_repository.create_run(
                started_at=started_at,
                completed_at=completed_at,
                results=results,
            )
        print(f"Check run created: {run.id}")
        print(f"Total: {run.total}")
        print(f"UP: {run.up}")
        print(f"DOWN: {run.down}")
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
