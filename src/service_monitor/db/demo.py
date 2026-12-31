import asyncio

from sqlalchemy.exc import IntegrityError

from service_monitor.db.models import ServiceORM
from service_monitor.db.session import database_sessions
from service_monitor.settings import get_settings


async def async_main() -> None:
    async with database_sessions(
        get_settings().database_url, echo=True
    ) as session_factory:
        async with session_factory() as session:
            service = ServiceORM(
                name="Google",
                url="https://google.com",
            )

            session.add(service)

            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                print("Database constraint violation")


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
