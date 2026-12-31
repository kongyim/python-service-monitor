import asyncio

from service_monitor.config import get_services
from service_monitor.db.session import database_sessions
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)
from service_monitor.settings import get_settings


async def async_main() -> None:
    async with database_sessions(get_settings().database_url) as session_factory:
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


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
