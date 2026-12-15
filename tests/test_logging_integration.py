import subprocess
import sys
from typing import Literal

import pytest


def run_logging_script(
    *,
    level: Literal["DEBUG", "INFO", "WARNING"],
    stream: Literal["stdout", "stderr"] = "stdout",
) -> subprocess.CompletedProcess[str]:
    script = f"""
import logging

from service_monitor.logging_config import configure_logging
from service_monitor.settings import Settings

settings = Settings(
    database_url="postgresql+psycopg://test:test@localhost/test",
    log_level={level!r},
    _env_file=None,
)

configure_logging(settings, stream={stream!r})

logger = logging.getLogger("service_monitor.demo")

logger.debug("APP_DEBUG_MESSAGE")
logger.info("APP_INFO_MESSAGE")
logger.warning("APP_WARNING_MESSAGE")

http_logger = logging.getLogger("httpx")

http_logger.info("HTTP_INFO_MESSAGE")
http_logger.warning("HTTP_WARNING_MESSAGE")
"""

    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )


def test_info_logging() -> None:
    result = run_logging_script(level="INFO")

    assert "APP_DEBUG_MESSAGE" not in result.stdout
    assert "APP_INFO_MESSAGE" in result.stdout
    assert "APP_WARNING_MESSAGE" in result.stdout


def test_debug_logging() -> None:
    result = run_logging_script(level="DEBUG")

    assert "APP_DEBUG_MESSAGE" in result.stdout
    assert "APP_INFO_MESSAGE" in result.stdout
    assert "APP_WARNING_MESSAGE" in result.stdout


def test_warning_logging() -> None:
    result = run_logging_script(level="WARNING")

    assert "APP_DEBUG_MESSAGE" not in result.stdout
    assert "APP_INFO_MESSAGE" not in result.stdout
    assert "APP_WARNING_MESSAGE" in result.stdout


def test_third_party_logging() -> None:
    result = run_logging_script(level="DEBUG")

    assert "HTTP_INFO_MESSAGE" not in result.stdout
    assert "HTTP_WARNING_MESSAGE" in result.stdout


@pytest.mark.parametrize(
    "stream",
    ["stdout", "stderr"],
)
def test_logging_stream(
    stream: Literal["stdout", "stderr"],
) -> None:
    result = run_logging_script(
        level="INFO",
        stream=stream,
    )

    if stream == "stdout":
        assert "APP_INFO_MESSAGE" in result.stdout
        assert "APP_INFO_MESSAGE" not in result.stderr
    else:
        assert "APP_INFO_MESSAGE" in result.stderr
        assert "APP_INFO_MESSAGE" not in result.stdout


def test_no_duplicate_application_logs() -> None:
    result = run_logging_script(level="INFO")

    assert result.stdout.count("APP_INFO_MESSAGE") == 1


def test_no_duplicate_http_logs() -> None:
    result = run_logging_script(level="DEBUG")

    assert result.stdout.count("HTTP_WARNING_MESSAGE") == 1
