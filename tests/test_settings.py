import pytest
from pydantic import ValidationError

from service_monitor.settings import Settings

# Pyright does not model BaseSettings runtime constructor options or env loading.

DATABASE_URL = "postgresql+psycopg://test:test@localhost/test"


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    return Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_default_log_level(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LOG_LEVEL", raising=False)

    settings = Settings(
        database_url=DATABASE_URL,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    assert settings.log_level == "INFO"


@pytest.mark.parametrize(
    "level",
    ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
)
def test_valid_log_levels(
    monkeypatch: pytest.MonkeyPatch,
    level: str,
) -> None:
    monkeypatch.setenv("LOG_LEVEL", level)

    settings = Settings(
        database_url=DATABASE_URL,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    assert settings.log_level == level


@pytest.mark.parametrize(
    "level",
    ["INVALID", "debug", "info", ""],
)
def test_invalid_log_levels(
    monkeypatch: pytest.MonkeyPatch,
    level: str,
) -> None:
    monkeypatch.setenv("LOG_LEVEL", level)

    with pytest.raises(ValidationError):
        Settings(
            database_url=DATABASE_URL,
            _env_file=None,  # pyright: ignore[reportCallIssue]
        )


@pytest.mark.parametrize("port", [0, -1, 65536])
def test_invalid_api_port(
    monkeypatch: pytest.MonkeyPatch,
    port: int,
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    with pytest.raises(ValidationError):
        Settings(
            database_url=DATABASE_URL,
            api_port=port,
            _env_file=None,  # pyright: ignore[reportCallIssue]
        )


def test_api_environment_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("API_HOST", "0.0.0.0")
    monkeypatch.setenv("API_PORT", "9000")
    monkeypatch.setenv("API_RELOAD", "true")

    settings = Settings(
        database_url=DATABASE_URL,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    assert settings.log_level == "DEBUG"
    assert settings.api_host == "0.0.0.0"
    assert settings.api_port == 9000
    assert settings.api_reload is True


def test_default_log_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(
        "LOG_FORMAT",
        raising=False,
    )

    settings = Settings(
        database_url=DATABASE_URL,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    assert settings.log_format == "text"


@pytest.mark.parametrize(
    "value",
    ["text", "json"],
)
def test_valid_log_formats(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("LOG_FORMAT", value)

    settings = Settings(
        database_url=DATABASE_URL,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    assert settings.log_format == value


@pytest.mark.parametrize(
    "value",
    ["xml", "JSON", "TEXT", ""],
)
def test_invalid_log_formats(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    monkeypatch.setenv("LOG_FORMAT", value)

    with pytest.raises(ValidationError):
        Settings(
            database_url=DATABASE_URL,
            _env_file=None,  # pyright: ignore[reportCallIssue]
        )
