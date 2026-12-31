import json
import subprocess
import sys
from textwrap import dedent
from typing import Any


def run_contextual_logging_script(
    body: str,
) -> list[dict[str, Any]]:
    setup = """
import asyncio
import logging

from service_monitor.logging_config import configure_logging
from service_monitor.logging_context import logging_context
from service_monitor.settings import Settings

settings = Settings(
    database_url="postgresql+psycopg://test:test@localhost/test",
    log_level="INFO",
    log_format="json",
    _env_file=None,
)

configure_logging(settings)

logger = logging.getLogger("service_monitor.demo")
"""

    script = dedent(setup) + "\n" + dedent(body)

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )

    assert result.stderr == ""

    return [json.loads(line) for line in result.stdout.splitlines()]


def test_manual_context_serialization() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="req-001",
            correlation_id="corr-001",
            trigger="manual",
        ):
            logger.info(
                "Monitoring completed",
                extra={
                    "event": "monitoring.completed",
                    "run_id": 42,
                },
            )
        """)

    assert len(records) == 1

    record = records[0]

    assert record["level"] == "INFO"
    assert record["event"] == "monitoring.completed"
    assert record["request_id"] == "req-001"
    assert record["correlation_id"] == "corr-001"
    assert record["trigger"] == "manual"
    assert record["run_id"] == 42


def test_scheduled_context_serialization() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="outer-request",
            correlation_id="outer-correlation",
            trigger="manual",
        ):
            with logging_context(
                request_id=None,
                correlation_id="scheduled-001",
                trigger="scheduled",
            ):
                logger.info(
                    "Scheduled monitoring completed",
                    extra={
                        "event": "monitoring.completed",
                    },
                )
        """)

    assert len(records) == 1

    record = records[0]

    assert record["event"] == "monitoring.completed"
    assert record["correlation_id"] == "scheduled-001"
    assert record["trigger"] == "scheduled"

    assert "request_id" not in record


def test_nested_context_restoration() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="req-001",
        ):
            logger.info("Request started")

            with logging_context(
                correlation_id="corr-001",
                trigger="manual",
            ):
                logger.info("Monitoring started")

            logger.info("Request completed")

        logger.info("Application idle")
        """)

    assert len(records) == 4

    started, monitoring, completed, idle = records

    assert started["request_id"] == "req-001"
    assert "correlation_id" not in started
    assert "trigger" not in started

    assert monitoring["request_id"] == "req-001"
    assert monitoring["correlation_id"] == "corr-001"
    assert monitoring["trigger"] == "manual"

    assert completed["request_id"] == "req-001"
    assert "correlation_id" not in completed
    assert "trigger" not in completed

    assert "request_id" not in idle
    assert "correlation_id" not in idle
    assert "trigger" not in idle


def test_context_does_not_leak_between_operations() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="req-001",
            correlation_id="corr-001",
            trigger="manual",
        ):
            logger.info("First operation")

        with logging_context(
            correlation_id="corr-002",
            trigger="scheduled",
        ):
            logger.info("Second operation")

        logger.info("Outside operations")
        """)

    assert len(records) == 3

    first, second, outside = records

    assert first["request_id"] == "req-001"
    assert first["correlation_id"] == "corr-001"
    assert first["trigger"] == "manual"

    assert "request_id" not in second
    assert second["correlation_id"] == "corr-002"
    assert second["trigger"] == "scheduled"

    assert "request_id" not in outside
    assert "correlation_id" not in outside
    assert "trigger" not in outside


def test_contextual_exception_serialization() -> None:
    records = run_contextual_logging_script("""
        try:
            with logging_context(
                request_id="req-error",
                correlation_id="corr-error",
                trigger="manual",
            ):
                try:
                    raise RuntimeError(
                        "Database connection failed"
                    )
                except RuntimeError:
                    logger.exception(
                        "Monitoring failed",
                        extra={
                            "event": "monitoring.failed",
                        },
                    )
                    raise
        except RuntimeError:
            pass

        logger.info("Application recovered")
        """)

    assert len(records) == 2

    failed, recovered = records

    assert failed["level"] == "ERROR"
    assert failed["event"] == "monitoring.failed"

    assert failed["request_id"] == "req-error"
    assert failed["correlation_id"] == "corr-error"
    assert failed["trigger"] == "manual"

    exception = failed["exception"]

    assert exception["type"] == "RuntimeError"
    assert exception["message"] == "Database connection failed"
    assert "Traceback" in exception["traceback"]
    assert "RuntimeError" in exception["traceback"]

    assert recovered["level"] == "INFO"

    assert "exception" not in recovered
    assert "request_id" not in recovered
    assert "correlation_id" not in recovered
    assert "trigger" not in recovered


def test_explicit_extra_overrides_context() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="context-request",
            correlation_id="context-correlation",
            trigger="manual",
        ):
            logger.info(
                "Explicit override",
                extra={
                    "request_id": "explicit-request",
                    "correlation_id": None,
                },
            )

            logger.info("Original context")
        """)

    assert len(records) == 2

    overridden, original = records

    assert overridden["request_id"] == "explicit-request"
    assert overridden["correlation_id"] is None
    assert overridden["trigger"] == "manual"

    assert original["request_id"] == "context-request"
    assert original["correlation_id"] == "context-correlation"
    assert original["trigger"] == "manual"


def test_concurrent_tasks_have_isolated_json_context() -> None:
    records = run_contextual_logging_script("""
        async def main():
            ready_a = asyncio.Event()
            ready_b = asyncio.Event()

            async def worker(
                name,
                own_ready,
                other_ready,
            ):
                with logging_context(
                    request_id=f"req-{name}",
                    correlation_id=f"corr-{name}",
                    trigger="manual",
                ):
                    logger.info(
                        f"{name} started",
                        extra={"event": "worker.started"},
                    )

                    own_ready.set()

                    await other_ready.wait()

                    logger.info(
                        f"{name} completed",
                        extra={"event": "worker.completed"},
                    )

            async with asyncio.TaskGroup() as group:
                group.create_task(
                    worker("A", ready_a, ready_b)
                )
                group.create_task(
                    worker("B", ready_b, ready_a)
                )

            logger.info("All workers completed")

        asyncio.run(main())
        """)

    assert len(records) == 5

    workers = [
        record for record in records if record.get("event", "").startswith("worker.")
    ]

    assert len(workers) == 4

    for name in ("A", "B"):
        task_records = [
            record for record in workers if record["request_id"] == f"req-{name}"
        ]

        assert len(task_records) == 2

        assert [record["event"] for record in task_records] == [
            "worker.started",
            "worker.completed",
        ]

        for record in task_records:
            assert record["correlation_id"] == f"corr-{name}"
            assert record["trigger"] == "manual"

        assert task_records[0]["message"] == f"{name} started"
        assert task_records[1]["message"] == f"{name} completed"

    final = records[-1]

    assert final["message"] == "All workers completed"
    assert "request_id" not in final
    assert "correlation_id" not in final
    assert "trigger" not in final


def test_no_duplicate_contextual_json_logs() -> None:
    records = run_contextual_logging_script("""
        with logging_context(
            request_id="req-001",
            correlation_id="corr-001",
            trigger="manual",
        ):
            logger.info(
                "Application event",
                extra={"event": "application.test"},
            )

            logging.getLogger(
                "uvicorn.error"
            ).info("Uvicorn error logger")

            logging.getLogger(
                "uvicorn.access"
            ).info("Uvicorn access logger")

            logging.getLogger(
                "apscheduler"
            ).info("Scheduler event")

            logging.getLogger(
                "httpx"
            ).warning("HTTP warning")

            logging.getLogger(
                "httpx"
            ).info("Filtered HTTP info")
        """)

    assert len(records) == 5

    messages = [record["message"] for record in records]

    expected_messages = [
        "Application event",
        "Uvicorn error logger",
        "Uvicorn access logger",
        "Scheduler event",
        "HTTP warning",
    ]

    for message in expected_messages:
        assert messages.count(message) == 1

    assert "Filtered HTTP info" not in messages

    for record in records:
        assert record["request_id"] == "req-001"
        assert record["correlation_id"] == "corr-001"
        assert record["trigger"] == "manual"
