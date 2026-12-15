from logging.config import dictConfig
from typing import Any, Literal

from service_monitor.settings import Settings


def build_logging_config(
    settings: Settings,
    *,
    stream: Literal["stdout", "stderr"] = "stdout",
) -> dict[str, Any]:
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": ("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"),
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "standard",
                "stream": f"ext://sys.{stream}",
            },
        },
        "loggers": {
            "service_monitor": {
                "level": settings.log_level,
                "handlers": [],
                "propagate": True,
            },
            "uvicorn": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
            "uvicorn.error": {
                "level": "INFO",
                "handlers": [],
                "propagate": True,
            },
            "uvicorn.access": {
                "level": "INFO",
                "handlers": ["console"],
                "propagate": False,
            },
            "apscheduler": {
                "level": "INFO",
                "handlers": [],
                "propagate": True,
            },
            "httpx": {
                "level": "WARNING",
                "handlers": [],
                "propagate": True,
            },
            "httpcore": {
                "level": "WARNING",
                "handlers": [],
                "propagate": True,
            },
            "sqlalchemy.engine": {
                "level": "WARNING",
                "handlers": [],
                "propagate": True,
            },
        },
        "root": {
            "level": "INFO",
            "handlers": ["console"],
        },
    }


def configure_logging(
    settings: Settings,
    *,
    stream: Literal["stdout", "stderr"] = "stdout",
) -> None:
    config = build_logging_config(
        settings,
        stream=stream,
    )
    dictConfig(config)
