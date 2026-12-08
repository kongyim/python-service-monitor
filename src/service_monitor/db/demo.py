import asyncio

from sqlalchemy.exc import IntegrityError

from service_monitor.db.engine import create_db_engine
from service_monitor.db.models import ServiceORM
from service_monitor.db.session import create_session_factory
from service_monitor.settings import get_settings


async def async_main() -> None:
    engine = create_db_engine(
        get_settings().database_url,
        echo=True,
    )

    session_factory = create_session_factory(engine)

    try:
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

    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
