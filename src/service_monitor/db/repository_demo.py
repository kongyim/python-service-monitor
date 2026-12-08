import asyncio

from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


async def async_main() -> None:
    engine = create_db_engine(
        get_settings().database_url,
        echo=True,
    )

    session_factory = create_session_factory(engine)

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
