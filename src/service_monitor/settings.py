from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


class Settings(BaseSettings):
    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str

    monitoring_enabled: bool = False

    monitoring_interval_seconds: float = Field(
        default=60.0,
        gt=0,
        allow_inf_nan=False,
    )

    monitoring_max_concurrency: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    monitoring_misfire_grace_time: int = Field(
        default=30,
        ge=1,
    )
    monitoring_shutdown_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        allow_inf_nan=False,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # pyright: ignore[reportCallIssue]
