from typing import Literal
from unittest.mock import patch

import pytest

from service_monitor.logging_config import (
    build_logging_config,
    configure_logging,
)
from service_monitor.settings import Settings

# Pyright does not model BaseSettings runtime constructor options or env loading.


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url=("postgresql+psycopg://test:test@localhost/test"),
        log_level="DEBUG",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )


def test_logging_config_version(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["version"] == 1
    assert config["disable_existing_loggers"] is False


def test_application_log_level(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["loggers"]["service_monitor"]["level"] == "DEBUG"


def test_default_console_stream(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["handlers"]["console"]["stream"] == "ext://sys.stdout"


def test_stderr_console_stream(
    settings: Settings,
) -> None:
    config = build_logging_config(
        settings,
        stream="stderr",
    )

    assert config["handlers"]["console"]["stream"] == "ext://sys.stderr"


@pytest.mark.parametrize(
    ("logger_name", "expected_level"),
    [
        ("uvicorn", "INFO"),
        ("uvicorn.error", "INFO"),
        ("uvicorn.access", "INFO"),
        ("apscheduler", "INFO"),
        ("httpx", "WARNING"),
        ("httpcore", "WARNING"),
        ("sqlalchemy.engine", "WARNING"),
    ],
)
def test_third_party_log_levels(
    settings: Settings,
    logger_name: str,
    expected_level: str,
) -> None:
    config = build_logging_config(settings)

    assert config["loggers"][logger_name]["level"] == expected_level


def test_root_logger_configuration(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["root"]["level"] == "INFO"
    assert config["root"]["handlers"] == ["console"]


def test_application_logger_propagation(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)
    logger_config = config["loggers"]["service_monitor"]

    assert logger_config["propagate"] is True
    assert logger_config["handlers"] == []


def test_configure_logging(
    settings: Settings,
) -> None:
    expected = build_logging_config(
        settings,
        stream="stderr",
    )

    with patch("service_monitor.logging_config.dictConfig") as mock_dict_config:
        configure_logging(
            settings,
            stream="stderr",
        )

    mock_dict_config.assert_called_once_with(expected)


@pytest.mark.parametrize(
    ("log_format", "expected"),
    [
        ("text", "standard"),
        ("json", "json"),
    ],
)
def test_formatter_selection(
    log_format: Literal["text", "json"],
    expected: str,
) -> None:
    settings = Settings(
        database_url=("postgresql+psycopg://test:test@localhost/test"),
        log_format=log_format,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    config = build_logging_config(settings)

    assert config["handlers"]["console"]["formatter"] == expected


def test_json_formatter_registration(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["formatters"]["json"]["()"] == (
        "service_monitor.logging_formatters.JsonFormatter"
    )


def test_context_filter_registration(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["filters"]["context"]["()"] == (
        "service_monitor.logging_filters.ContextFilter"
    )


def test_console_handler_uses_context_filter(
    settings: Settings,
) -> None:
    config = build_logging_config(settings)

    assert config["handlers"]["console"]["filters"] == [
        "context",
    ]
