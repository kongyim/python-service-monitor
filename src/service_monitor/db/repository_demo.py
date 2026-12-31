import asyncio

from service_monitor.db.session import database_sessions
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


async def async_main() -> None:
    async with database_sessions(
        get_settings().database_url, echo=True
    ) as session_factory:
        try:
            async with session_factory.begin() as session:
                repository = SqlAlchemyServiceRepository(session)

                await repository.create(
                    name="Rollback Test",
                    url="https://example.com",
                )

                raise RuntimeError("Simulated failure")
        except RuntimeError as exc:
            if str(exc) != "Simulated failure":
                raise
            print("Simulated failure caught")

        async with session_factory() as session:
            repository = SqlAlchemyServiceRepository(session)

            service = await repository.get_by_name(
                "Rollback Test",
            )

            assert service is None
            print("Rollback verified successfully")


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
