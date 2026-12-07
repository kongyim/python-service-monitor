import asyncio

from sqlalchemy import text

from service_monitor.db.engine import create_db_engine
from service_monitor.settings import get_settings


async def async_main() -> None:
    settings = get_settings()

    engine = create_db_engine(settings.database_url, echo=True)

    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT 1 AS id, 'Google' AS name",
                ),
            )

            row = result.one()

            print(row)
            print(row.id)
            print(row.name)

    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
