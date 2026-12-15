import json
import logging
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from service_monitor.logging_formatters import (
    JsonFormatter,
    normalize_value,
    serialize_value,
)


def make_record(
    *,
    message: str = "Monitoring completed",
    level: int = logging.INFO,
    args: tuple[Any, ...] = (),
    extra: dict[str, Any] | None = None,
) -> logging.LogRecord:
    record = logging.LogRecord(
        name="service_monitor.demo",
        level=level,
        pathname="demo.py",
        lineno=42,
        msg=message,
        args=args,
        exc_info=None,
    )

    if extra is not None:
        for key, value in extra.items():
            setattr(record, key, value)

    return record


def test_standard_fields() -> None:
    formatter = JsonFormatter()
    record = make_record()

    data = json.loads(formatter.format(record))

    assert data["level"] == "INFO"
    assert data["logger"] == "service_monitor.demo"
    assert data["message"] == "Monitoring completed"
    assert "timestamp" in data


def test_utc_timestamp() -> None:
    formatter = JsonFormatter()
    record = make_record()

    expected = datetime(
        2026,
        12,
        15,
        12,
        30,
        0,
        123000,
        tzinfo=UTC,
    )

    record.created = expected.timestamp()

    data = json.loads(formatter.format(record))

    assert data["timestamp"] == ("2026-12-15T12:30:00.123+00:00")


def test_message_formatting() -> None:
    record = make_record(
        message="Monitoring completed: %d services",
        args=(8,),
    )

    data = json.loads(JsonFormatter().format(record))

    assert data["message"] == ("Monitoring completed: 8 services")


def test_unicode_message() -> None:
    record = make_record(
        message="網站監察完成",
    )

    output = JsonFormatter().format(record)

    assert "網站監察完成" in output
    assert json.loads(output)["message"] == "網站監察完成"


def test_structured_fields() -> None:
    record = make_record(
        extra={
            "event": "monitoring.completed",
            "run_id": 42,
            "total": 8,
            "up": 6,
            "down": 2,
            "duration_ms": 5372.15,
        },
    )

    data = json.loads(JsonFormatter().format(record))

    assert data["event"] == "monitoring.completed"
    assert data["run_id"] == 42
    assert data["total"] == 8
    assert data["up"] == 6
    assert data["down"] == 2
    assert data["duration_ms"] == 5372.15

    assert isinstance(data["run_id"], int)
    assert isinstance(data["duration_ms"], float)


def test_unknown_fields_are_excluded() -> None:
    record = make_record(
        extra={
            "run_id": 42,
            "api_key": "example-secret",
            "password": "example-password",
            "unknown_field": "unknown-value",
        },
    )

    output = JsonFormatter().format(record)
    data = json.loads(output)

    assert data["run_id"] == 42
    assert "api_key" not in data
    assert "password" not in data
    assert "unknown_field" not in data
    assert "example-secret" not in output
    assert "example-password" not in output


def test_missing_optional_fields() -> None:
    record = make_record()

    data = json.loads(JsonFormatter().format(record))

    assert "run_id" not in data
    assert "service_id" not in data
    assert "status_code" not in data
    assert "exception" not in data
    assert "stack" not in data


def test_explicit_none_is_preserved() -> None:
    record = make_record(
        extra={
            "status_code": None,
        },
    )

    data = json.loads(JsonFormatter().format(record))

    assert "status_code" in data
    assert data["status_code"] is None


def test_exception_formatting() -> None:
    record = make_record(
        level=logging.ERROR,
        message="Calculation failed",
    )

    try:
        raise ValueError("Invalid monitoring data")
    except ValueError:
        record.exc_info = sys.exc_info()

    output = JsonFormatter().format(record)
    data = json.loads(output)

    exception = data["exception"]

    assert exception["type"] == "ValueError"
    assert exception["message"] == "Invalid monitoring data"

    assert "Traceback" in exception["traceback"]
    assert "ValueError" in exception["traceback"]
    assert "Invalid monitoring data" in exception["traceback"]


def test_empty_exception_information() -> None:
    record = make_record()

    record.exc_info = (None, None, None)

    data = json.loads(JsonFormatter().format(record))

    assert "exception" not in data


def test_stack_information() -> None:
    record = make_record()

    record.stack_info = "Stack (most recent call last):\n  File demo.py, line 42"

    data = json.loads(JsonFormatter().format(record))

    assert "stack" in data
    assert "demo.py" in data["stack"]


def test_single_line_json_output() -> None:
    record = make_record(
        message="First line\nSecond line",
    )

    try:
        raise RuntimeError("Monitoring failed")
    except RuntimeError:
        record.exc_info = sys.exc_info()

    output = JsonFormatter().format(record)

    assert len(output.splitlines()) == 1

    data = json.loads(output)

    assert data["message"] == "First line\nSecond line"
    assert "RuntimeError" in data["exception"]["traceback"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            datetime(
                2026,
                12,
                15,
                12,
                30,
                tzinfo=UTC,
            ),
            "2026-12-15T12:30:00+00:00",
        ),
        (
            date(2026, 12, 15),
            "2026-12-15",
        ),
        (
            UUID("550e8400-e29b-41d4-a716-446655440000"),
            "550e8400-e29b-41d4-a716-446655440000",
        ),
        (
            Decimal("12.5000"),
            "12.5000",
        ),
    ],
)
def test_serialize_value(
    value: object,
    expected: str,
) -> None:
    assert serialize_value(value) == expected


def test_unsupported_object() -> None:
    class CustomObject:
        def __str__(self) -> str:
            raise AssertionError("__str__ should not be called")

    value = CustomObject()

    assert serialize_value(value) == ("<unsupported:CustomObject>")


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_non_finite_float(value: float) -> None:
    assert normalize_value(value) is None


def test_finite_float() -> None:
    assert normalize_value(5372.15) == 5372.15


def test_nested_normalization() -> None:
    value = {
        "duration_ms": float("nan"),
        "samples": [
            100.0,
            float("inf"),
            {
                "duration_ms": float("-inf"),
            },
        ],
        "coordinates": (1, 2),
    }

    result = normalize_value(value)

    assert result == {
        "duration_ms": None,
        "samples": [
            100.0,
            None,
            {
                "duration_ms": None,
            },
        ],
        "coordinates": [1, 2],
    }


def test_non_string_dictionary_keys() -> None:
    value = {
        "valid": 42,
        123: "invalid key",
    }

    assert normalize_value(value) == {
        "valid": 42,
    }


def test_normalization_does_not_mutate_input() -> None:
    original = {
        "samples": [float("inf"), 100.0],
    }

    normalized = normalize_value(original)

    assert normalized == {
        "samples": [None, 100.0],
    }

    assert original == {
        "samples": [float("inf"), 100.0],
    }

    assert normalized is not original


def test_formatter_serializes_uuid() -> None:
    value = UUID("550e8400-e29b-41d4-a716-446655440000")

    record = make_record(
        extra={
            "correlation_id": value,
        },
    )

    data = json.loads(JsonFormatter().format(record))

    assert data["correlation_id"] == str(value)


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_formatter_normalizes_non_finite_float(
    value: float,
) -> None:
    record = make_record(
        extra={
            "duration_ms": value,
        },
    )

    output = JsonFormatter().format(record)
    data = json.loads(output)

    assert data["duration_ms"] is None
    assert "NaN" not in output
    assert "Infinity" not in output
