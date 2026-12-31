import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from service_monitor.db.session import database_sessions

DATABASE_URL = "postgresql+psycopg://test:test@localhost/test"


async def test_sessions_are_independent_and_do_not_autocommit() -> None:
    # No connection is opened: session creation itself must remain lazy.
    async with database_sessions(DATABASE_URL) as factory:
        async with factory() as first, factory() as second:
            assert first is not second
            assert first.bind is second.bind
            assert not first.sync_session.expire_on_commit
            assert not second.sync_session.expire_on_commit
            async with first.begin():
                assert first.in_transaction()
                assert not second.in_transaction()
            assert not first.in_transaction()


async def test_cancellation_disposes_engine_after_session_cleanup() -> None:
    started = asyncio.Event()
    cleanup: list[str] = []
    dispose = AsyncMock(side_effect=lambda: cleanup.append("engine"))

    async def work() -> None:
        async with database_sessions(DATABASE_URL) as factory:
            try:
                async with factory() as session:
                    try:
                        async with session.begin():
                            started.set()
                            await asyncio.Event().wait()
                    finally:
                        assert not session.in_transaction()
                        cleanup.append("transaction")
            finally:
                cleanup.append("session")

    with patch("sqlalchemy.ext.asyncio.AsyncEngine.dispose", dispose):
        task = asyncio.create_task(work())
        await asyncio.wait_for(started.wait(), timeout=2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert cleanup == ["transaction", "session", "engine"]
    dispose.assert_awaited_once_with()
