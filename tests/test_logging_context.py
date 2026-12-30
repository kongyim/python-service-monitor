import asyncio
from uuid import UUID

import pytest

from service_monitor.logging_context import (
    MonitoringTrigger,
    generate_correlation_id,
    get_correlation_id,
    get_request_id,
    get_trigger,
    logging_context,
)


def read_context() -> tuple[
    str | None,
    str | None,
    MonitoringTrigger | None,
]:
    return (
        get_request_id(),
        get_correlation_id(),
        get_trigger(),
    )


def test_default_context_values() -> None:
    assert read_context() == (
        None,
        None,
        None,
    )


def test_generate_correlation_id_returns_uuid4() -> None:
    correlation_id = generate_correlation_id()

    parsed = UUID(correlation_id)

    assert parsed.version == 4
    assert str(parsed) == correlation_id


def test_generate_correlation_ids_are_different() -> None:
    first = generate_correlation_id()
    second = generate_correlation_id()

    assert first != second


def test_sets_and_restores_context() -> None:
    assert read_context() == (None, None, None)

    with logging_context(
        request_id="req-001",
        correlation_id="corr-001",
        trigger="manual",
    ):
        assert read_context() == (
            "req-001",
            "corr-001",
            "manual",
        )

    assert read_context() == (None, None, None)


def test_omitted_fields_inherit_outer_context() -> None:
    with logging_context(
        request_id="req-outer",
        correlation_id="corr-outer",
        trigger="manual",
    ):
        with logging_context(
            request_id="req-inner",
        ):
            assert read_context() == (
                "req-inner",
                "corr-outer",
                "manual",
            )

        assert read_context() == (
            "req-outer",
            "corr-outer",
            "manual",
        )

    assert read_context() == (None, None, None)


def test_nested_context_overrides_and_restores() -> None:
    with logging_context(
        request_id="req-outer",
        correlation_id="corr-outer",
        trigger="manual",
    ):
        with logging_context(
            request_id="req-inner",
            correlation_id="corr-inner",
            trigger="scheduled",
        ):
            assert read_context() == (
                "req-inner",
                "corr-inner",
                "scheduled",
            )

        assert read_context() == (
            "req-outer",
            "corr-outer",
            "manual",
        )

    assert read_context() == (None, None, None)


def test_explicit_none_clears_inherited_context() -> None:
    with logging_context(
        request_id="req-outer",
        correlation_id="corr-outer",
        trigger="manual",
    ):
        with logging_context(
            request_id=None,
            correlation_id=None,
            trigger=None,
        ):
            assert read_context() == (
                None,
                None,
                None,
            )

        assert read_context() == (
            "req-outer",
            "corr-outer",
            "manual",
        )

    assert read_context() == (None, None, None)


def test_empty_context_preserves_existing_values() -> None:
    with logging_context(
        request_id="req-001",
        correlation_id="corr-001",
        trigger="manual",
    ):
        before = read_context()

        with logging_context():
            assert read_context() == before

        assert read_context() == before

    assert read_context() == (None, None, None)


def test_context_is_restored_after_exception() -> None:
    with pytest.raises(
        RuntimeError,
        match="Monitoring failed",
    ):
        with logging_context(
            request_id="req-001",
            correlation_id="corr-001",
            trigger="manual",
        ):
            assert read_context() == (
                "req-001",
                "corr-001",
                "manual",
            )

            raise RuntimeError("Monitoring failed")

    assert read_context() == (None, None, None)


def test_nested_exception_restores_outer_context() -> None:
    with logging_context(
        request_id="req-outer",
        correlation_id="corr-outer",
        trigger="manual",
    ):
        with pytest.raises(
            ValueError,
            match="Inner operation failed",
        ):
            with logging_context(
                request_id=None,
                correlation_id="corr-inner",
                trigger="scheduled",
            ):
                assert read_context() == (
                    None,
                    "corr-inner",
                    "scheduled",
                )

                raise ValueError(
                    "Inner operation failed",
                )

        assert read_context() == (
            "req-outer",
            "corr-outer",
            "manual",
        )

    assert read_context() == (None, None, None)


async def test_concurrent_tasks_have_isolated_context() -> None:
    first_ready = asyncio.Event()
    second_ready = asyncio.Event()

    async def worker_a() -> None:
        with logging_context(
            request_id="req-A",
            correlation_id="corr-A",
            trigger="manual",
        ):
            first_ready.set()

            await second_ready.wait()

            assert read_context() == (
                "req-A",
                "corr-A",
                "manual",
            )

        assert read_context() == (None, None, None)

    async def worker_b() -> None:
        await first_ready.wait()

        with logging_context(
            request_id=None,
            correlation_id="corr-B",
            trigger="scheduled",
        ):
            second_ready.set()

            assert read_context() == (
                None,
                "corr-B",
                "scheduled",
            )

        assert read_context() == (None, None, None)

    async with asyncio.timeout(2):
        async with asyncio.TaskGroup() as group:
            group.create_task(worker_a())
            group.create_task(worker_b())

    assert read_context() == (None, None, None)


async def test_task_group_inherits_parent_context() -> None:
    async def child():
        return read_context()

    with logging_context(
        request_id="req-parent",
        correlation_id="corr-parent",
        trigger="manual",
    ):
        async with asyncio.TaskGroup() as group:
            first = group.create_task(child())
            second = group.create_task(child())

        expected = (
            "req-parent",
            "corr-parent",
            "manual",
        )

        assert first.result() == expected
        assert second.result() == expected
        assert read_context() == expected

    assert read_context() == (None, None, None)


async def test_child_context_does_not_modify_parent() -> None:
    async def child() -> None:
        with logging_context(
            correlation_id="corr-child",
        ):
            assert read_context() == (
                "req-parent",
                "corr-child",
                "manual",
            )

    with logging_context(
        request_id="req-parent",
        correlation_id="corr-parent",
        trigger="manual",
    ):
        task = asyncio.create_task(child())

        await task

        assert read_context() == (
            "req-parent",
            "corr-parent",
            "manual",
        )

    assert read_context() == (None, None, None)


async def test_context_is_restored_after_cancellation() -> None:
    started = asyncio.Event()
    blocker = asyncio.Event()

    async def worker() -> None:
        with logging_context(
            request_id="req-outer",
            correlation_id="corr-outer",
            trigger="manual",
        ):
            try:
                with logging_context(
                    request_id=None,
                    correlation_id="corr-inner",
                    trigger="scheduled",
                ):
                    assert read_context() == (
                        None,
                        "corr-inner",
                        "scheduled",
                    )

                    started.set()

                    await blocker.wait()

            finally:
                assert read_context() == (
                    "req-outer",
                    "corr-outer",
                    "manual",
                )

    task = asyncio.create_task(worker())

    try:
        async with asyncio.timeout(2):
            await started.wait()

        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

        assert task.cancelled()

    finally:
        if not task.done():
            task.cancel()

        await asyncio.gather(
            task,
            return_exceptions=True,
        )

    assert read_context() == (None, None, None)
