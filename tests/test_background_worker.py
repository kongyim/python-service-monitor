import asyncio
import logging
from unittest.mock import AsyncMock

import pytest

from service_monitor.background.worker import (
    run_periodic_job,
    stop_background_task,
)


@pytest.mark.parametrize(
    "interval",
    [0, -1, -10],
)
async def test_invalid_interval(
    interval: float,
) -> None:
    job = AsyncMock()

    with pytest.raises(
        ValueError,
        match="interval_seconds must be greater than 0",
    ):
        await run_periodic_job(
            job,
            interval_seconds=interval,
        )

    job.assert_not_awaited()


async def test_background_job_executes() -> None:
    executed = asyncio.Event()

    async def job() -> None:
        executed.set()

    task = asyncio.create_task(
        run_periodic_job(
            job,
            interval_seconds=60,
        )
    )

    try:
        await asyncio.wait_for(
            executed.wait(),
            timeout=2,
        )

        assert executed.is_set()
        assert not task.done()

    finally:
        await stop_background_task(task)

    assert task.cancelled()


async def test_worker_executes_repeatedly() -> None:
    executed_twice = asyncio.Event()

    calls = 0

    async def job() -> None:
        nonlocal calls

        calls += 1

        if calls >= 2:
            executed_twice.set()

    task = asyncio.create_task(
        run_periodic_job(
            job,
            interval_seconds=0.001,
        )
    )

    try:
        await asyncio.wait_for(
            executed_twice.wait(),
            timeout=2,
        )

        assert calls >= 2

    finally:
        await stop_background_task(task)


async def test_worker_recovers_from_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    recovered = asyncio.Event()

    calls = 0

    async def job() -> None:
        nonlocal calls

        calls += 1

        if calls == 1:
            raise RuntimeError("Temporary database failure")

        recovered.set()

    task = asyncio.create_task(
        run_periodic_job(
            job,
            interval_seconds=0.001,
        )
    )

    try:
        with caplog.at_level(logging.ERROR):
            await asyncio.wait_for(
                recovered.wait(),
                timeout=2,
            )

        assert calls >= 2

        assert "Background job failed" in caplog.text

        assert "Temporary database failure" in caplog.text

    finally:
        await stop_background_task(task)


async def test_cancellation_during_job() -> None:
    started = asyncio.Event()
    cleaned_up = asyncio.Event()
    blocker = asyncio.Event()

    async def job() -> None:
        started.set()

        try:
            await blocker.wait()

        finally:
            cleaned_up.set()

    task = asyncio.create_task(
        run_periodic_job(
            job,
            interval_seconds=60,
        )
    )

    try:
        await asyncio.wait_for(
            started.wait(),
            timeout=2,
        )

    finally:
        await stop_background_task(task)

    assert task.done()
    assert task.cancelled()
    assert cleaned_up.is_set()


async def test_cancellation_during_sleep() -> None:
    executed = asyncio.Event()

    async def job() -> None:
        executed.set()

    task = asyncio.create_task(
        run_periodic_job(
            job,
            interval_seconds=60,
        )
    )

    try:
        await asyncio.wait_for(
            executed.wait(),
            timeout=2,
        )

    finally:
        await stop_background_task(task)

    assert task.done()
    assert task.cancelled()


async def test_stop_completed_task() -> None:
    async def job() -> None:
        return None

    task = asyncio.create_task(job())

    await task

    assert task.done()

    await stop_background_task(task)

    assert task.done()
    assert not task.cancelled()


async def test_stop_failed_task() -> None:
    async def job() -> None:
        raise RuntimeError("Unexpected task failure")

    task = asyncio.create_task(job())

    with pytest.raises(
        RuntimeError,
        match="Unexpected task failure",
    ):
        await task

    assert task.done()

    with pytest.raises(
        RuntimeError,
        match="Unexpected task failure",
    ):
        await stop_background_task(task)
