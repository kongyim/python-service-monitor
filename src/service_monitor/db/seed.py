import asyncio

from service_monitor.config import get_services
from service_monitor.db.engine import create_db_engine
from service_monitor.db.session import create_session_factory
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


async def async_main() -> None:
    engine = create_db_engine(
        get_settings().database_url,
    )
    session_factory = create_session_factory(engine)

    try:
        async with session_factory.begin() as session:
            repository = SqlAlchemyServiceRepository(session)

            for config in get_services():
                existing = await repository.get_by_name(
                    config.name,
                )
                if existing is not None:
                    print(f"Skipped: {config.name}")
                    continue
                await repository.create(
                    name=config.name,
                    url=config.url,
                )
                print(f"Created: {config.name}")
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
