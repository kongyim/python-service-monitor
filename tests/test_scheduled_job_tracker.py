import asyncio

import pytest

from service_monitor.background.tracker import ScheduledJobTracker


def test_initial_state() -> None:
    tracker = ScheduledJobTracker()

    assert tracker.is_accepting
    assert tracker.active_count == 0


async def test_successful_execution() -> None:
    tracker = ScheduledJobTracker()

    async def job() -> int:
        assert tracker.active_count == 1
        return 123

    result = await tracker.run(job)

    assert result == 123
    assert tracker.active_count == 0


async def test_rejects_new_jobs() -> None:
    tracker = ScheduledJobTracker()

    tracker.stop_accepting()

    async def job() -> int:
        raise AssertionError("Job should not execute")

    result = await tracker.run(job)

    assert result is None
    assert not tracker.is_accepting
    assert tracker.active_count == 0


async def test_cleanup_after_failure() -> None:
    tracker = ScheduledJobTracker()

    async def job() -> None:
        raise RuntimeError("Job failed")

    with pytest.raises(RuntimeError, match="Job failed"):
        await tracker.run(job)

    assert tracker.active_count == 0


async def test_drain_when_idle() -> None:
    tracker = ScheduledJobTracker()

    await tracker.drain(timeout_seconds=1)

    assert not tracker.is_accepting
    assert tracker.active_count == 0


async def test_drain_allows_job_to_complete() -> None:
    tracker = ScheduledJobTracker()

    started = asyncio.Event()
    release = asyncio.Event()

    async def job() -> int:
        started.set()
        await release.wait()

        return 123

    task = asyncio.create_task(tracker.run(job))

    try:
        await asyncio.wait_for(started.wait(), timeout=2)

        tracker.stop_accepting()

        drain_task = asyncio.create_task(tracker.drain(timeout_seconds=2))

        try:
            await asyncio.sleep(0)

            assert not drain_task.done()
            assert tracker.active_count == 1

            release.set()

            await asyncio.wait_for(drain_task, timeout=2)

        finally:
            release.set()
            await asyncio.gather(drain_task)

        assert await task == 123

    finally:
        release.set()
        await asyncio.gather(task)

    assert tracker.active_count == 0
    assert not tracker.is_accepting


async def test_drain_cancels_job_after_timeout() -> None:
    tracker = ScheduledJobTracker()

    started = asyncio.Event()
    cleaned_up = asyncio.Event()

    async def job() -> None:
        started.set()

        try:
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            cleaned_up.set()

    task = asyncio.create_task(tracker.run(job))

    try:
        await asyncio.wait_for(started.wait(), timeout=2)

        await tracker.drain(timeout_seconds=0.05)

        assert task.cancelled()
        assert cleaned_up.is_set()
        assert tracker.active_count == 0
        assert not tracker.is_accepting

    finally:
        if not task.done():
            task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True,
        )


@pytest.mark.parametrize(
    "timeout",
    [0, -1, float("inf"), float("nan")],
)
async def test_rejects_invalid_timeout(
    timeout: float,
) -> None:
    tracker = ScheduledJobTracker()

    with pytest.raises(ValueError):
        await tracker.drain(timeout_seconds=timeout)

    assert tracker.is_accepting


async def test_job_cannot_drain_itself() -> None:
    tracker = ScheduledJobTracker()

    async def job() -> None:
        await tracker.drain(timeout_seconds=1)

    with pytest.raises(
        RuntimeError,
        match="A tracked job cannot drain itself",
    ):
        await tracker.run(job)

    assert tracker.active_count == 0
