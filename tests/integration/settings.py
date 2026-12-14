from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)
from sqlalchemy.engine import make_url


class TestDatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.test",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    test_database_url: str

    def get_safe_database_url(self) -> str:
        url = make_url(self.test_database_url)

        if (
            url.drivername != "postgresql+psycopg"
            or url.host not in {"localhost", "127.0.0.1"}
            or url.port != 5433
            or url.database != "service_monitor_test"
            or url.username != "monitor_test"
        ):
            raise ValueError("Unsafe integration test database configuration")

        return self.test_database_url
