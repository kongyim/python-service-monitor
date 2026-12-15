import json
import subprocess
import sys
from typing import Literal

import pytest


def run_json_logging_script(
    *,
    level: Literal["DEBUG", "INFO"] = "INFO",
    stream: Literal["stdout", "stderr"] = "stdout",
) -> subprocess.CompletedProcess[str]:
    script = f"""
import logging

from service_monitor.logging_config import configure_logging
from service_monitor.settings import Settings

settings = Settings(
    database_url="postgresql+psycopg://test:test@localhost/test",
    log_level={level!r},
    log_format="json",
    _env_file=None,
)

configure_logging(settings, stream={stream!r})

logger = logging.getLogger("service_monitor.demo")

logger.debug("Debug message")

logger.info(
    "Monitoring completed",
    extra={{
        "event": "monitoring.completed",
        "run_id": 42,
        "total": 8,
        "up": 6,
        "down": 2,
    }},
)

try:
    raise ValueError("Example error")
except ValueError:
    logger.exception("Monitoring failed")

logging.getLogger("httpx").info("HTTP info")
logging.getLogger("httpx").warning("HTTP warning")
"""

    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )


def test_json_logging_output() -> None:
    result = run_json_logging_script()

    records = [json.loads(line) for line in result.stdout.splitlines()]

    assert len(records) == 3

    completed = records[0]

    assert completed["level"] == "INFO"
    assert completed["event"] == "monitoring.completed"
    assert completed["run_id"] == 42
    assert completed["total"] == 8

    assert result.stderr == ""


def test_json_debug_logging() -> None:
    result = run_json_logging_script(
        level="DEBUG",
    )

    records = [json.loads(line) for line in result.stdout.splitlines()]

    assert len(records) == 4
    assert records[0]["level"] == "DEBUG"
    assert records[0]["message"] == "Debug message"


def test_json_exception_logging() -> None:
    result = run_json_logging_script()

    records = [json.loads(line) for line in result.stdout.splitlines()]

    error = next(record for record in records if record["level"] == "ERROR")

    assert error["exception"]["type"] == "ValueError"
    assert error["exception"]["message"] == "Example error"
    assert "Traceback" in error["exception"]["traceback"]


@pytest.mark.parametrize(
    "stream",
    ["stdout", "stderr"],
)
def test_json_logging_stream(
    stream: Literal["stdout", "stderr"],
) -> None:
    result = run_json_logging_script(
        stream=stream,
    )

    output = result.stdout if stream == "stdout" else result.stderr

    other_output = result.stderr if stream == "stdout" else result.stdout

    records = [json.loads(line) for line in output.splitlines()]

    assert len(records) == 3
    assert other_output == ""


def test_no_duplicate_json_logs() -> None:
    result = run_json_logging_script()

    records = [json.loads(line) for line in result.stdout.splitlines()]

    messages = [record["message"] for record in records]

    assert messages.count("Monitoring completed") == 1
    assert messages.count("Monitoring failed") == 1
    assert messages.count("HTTP warning") == 1
    assert "HTTP info" not in messages
