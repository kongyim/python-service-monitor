import logging

from service_monitor.logging_context import logging_context
from service_monitor.logging_filters import ContextFilter


def make_record() -> logging.LogRecord:
    return logging.LogRecord(
        name="service_monitor.demo",
        level=logging.INFO,
        pathname="demo.py",
        lineno=10,
        msg="Checking service",
        args=(),
        exc_info=None,
    )


def test_filter_injects_context_fields() -> None:
    record = make_record()

    with logging_context(
        request_id="req-001",
        correlation_id="corr-001",
        trigger="manual",
    ):
        result = ContextFilter().filter(record)

    assert result is True

    assert vars(record)["request_id"] == "req-001"
    assert vars(record)["correlation_id"] == "corr-001"
    assert vars(record)["trigger"] == "manual"


def test_filter_without_context() -> None:
    record = make_record()

    result = ContextFilter().filter(record)

    assert result is True

    assert not hasattr(record, "request_id")
    assert not hasattr(record, "correlation_id")
    assert not hasattr(record, "trigger")


def test_filter_preserves_explicit_fields() -> None:
    record = make_record()

    vars(record)["correlation_id"] = "explicit-id"

    with logging_context(
        correlation_id="context-id",
    ):
        ContextFilter().filter(record)

    assert vars(record)["correlation_id"] == "explicit-id"


def test_filter_preserves_explicit_none() -> None:
    record = make_record()

    vars(record)["correlation_id"] = None

    with logging_context(
        correlation_id="context-id",
    ):
        ContextFilter().filter(record)

    assert vars(record)["correlation_id"] is None


def test_filter_does_not_leak_context() -> None:
    context_filter = ContextFilter()

    first_record = make_record()
    second_record = make_record()

    with logging_context(
        correlation_id="corr-001",
    ):
        context_filter.filter(first_record)

    context_filter.filter(second_record)

    assert vars(first_record)["correlation_id"] == "corr-001"
    assert not hasattr(second_record, "correlation_id")
