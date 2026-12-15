import uvicorn

from service_monitor.logging_config import build_logging_config
from service_monitor.settings import get_settings


def main() -> None:
    settings = get_settings()

    uvicorn.run(
        "service_monitor.api.app:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_config=build_logging_config(settings),
    )


if __name__ == "__main__":
    main()
