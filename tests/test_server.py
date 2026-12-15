from unittest.mock import patch

from service_monitor.logging_config import (
    build_logging_config,
)
from service_monitor.server import main
from service_monitor.settings import Settings

# Pyright does not model BaseSettings runtime constructor options or env loading.


def test_server_main() -> None:
    settings = Settings(
        database_url=("postgresql+psycopg://test:test@localhost/test"),
        log_level="DEBUG",
        api_host="127.0.0.1",
        api_port=9000,
        api_reload=False,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with (
        patch(
            "service_monitor.server.get_settings",
            return_value=settings,
        ) as mock_get_settings,
        patch("service_monitor.server.uvicorn.run") as mock_run,
    ):
        main()

    mock_get_settings.assert_called_once_with()

    mock_run.assert_called_once_with(
        "service_monitor.api.app:app",
        host="127.0.0.1",
        port=9000,
        reload=False,
        log_config=build_logging_config(settings),
    )


def test_server_reload_enabled() -> None:
    settings = Settings(
        database_url=("postgresql+psycopg://test:test@localhost/test"),
        log_level="INFO",
        api_host="127.0.0.1",
        api_port=8000,
        api_reload=True,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with (
        patch(
            "service_monitor.server.get_settings",
            return_value=settings,
        ),
        patch("service_monitor.server.uvicorn.run") as mock_run,
    ):
        main()

    mock_run.assert_called_once_with(
        "service_monitor.api.app:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_config=build_logging_config(settings),
    )
