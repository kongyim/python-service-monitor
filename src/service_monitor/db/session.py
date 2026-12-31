from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

from service_monitor.db.engine import create_db_engine


def create_session_factory(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )


@asynccontextmanager
async def database_sessions(
    database_url: str, *, echo: bool = False
) -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    """Own an engine and its pool; callers own sessions and transactions.

    Use once per application lifespan or Lambda invocation, never globally
    across event loops. Each request or job opens its own session.
    """
    engine = create_db_engine(database_url, echo=echo)
    try:
        yield create_session_factory(engine)
    finally:
        await engine.dispose()
