import json
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from math import isfinite
from typing import Any, cast, override
from uuid import UUID

STRUCTURED_FIELDS = (
    "event",
    "run_id",
    "service_id",
    "service_name",
    "status",
    "status_code",
    "duration_ms",
    "total",
    "up",
    "down",
    "correlation_id",
    "request_id",
    "trigger",
)


def serialize_value(value: object) -> str:
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, Decimal):
        return str(value)

    return f"<unsupported:{type(value).__name__}>"


def normalize_value(value: object) -> object:
    if isinstance(value, float):
        return value if isfinite(value) else None

    if isinstance(value, dict):
        mapping = cast(dict[object, object], value)
        return {
            key: normalize_value(item)
            for key, item in mapping.items()
            if isinstance(key, str)
        }

    if isinstance(value, (list, tuple)):
        items = cast(list[object] | tuple[object, ...], value)
        return [normalize_value(item) for item in items]

    return value


class JsonFormatter(logging.Formatter):
    @override
    def format(self, record: logging.LogRecord) -> str:
        log_data: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=UTC,
            ).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        for field in STRUCTURED_FIELDS:
            if hasattr(record, field):
                log_data[field] = normalize_value(getattr(record, field))

        if record.exc_info:
            exc_type, exc_value, _ = record.exc_info

            if exc_type is not None:
                log_data["exception"] = {
                    "type": exc_type.__name__,
                    "message": str(exc_value),
                    "traceback": self.formatException(record.exc_info),
                }

        if record.stack_info:
            log_data["stack"] = self.formatStack(record.stack_info)

        return json.dumps(
            log_data,
            ensure_ascii=False,
            default=serialize_value,
            allow_nan=False,
        )
