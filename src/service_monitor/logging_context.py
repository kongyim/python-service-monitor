from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from enum import Enum
from typing import Literal
from uuid import uuid4

type MonitoringTrigger = Literal[
    "manual",
    "scheduled",
]


class _Unset(Enum):
    VALUE = "UNSET"


_UNSET = _Unset.VALUE


_request_id_var: ContextVar[str | None] = ContextVar(
    "request_id",
    default=None,
)

_correlation_id_var: ContextVar[str | None] = ContextVar(
    "correlation_id",
    default=None,
)

_trigger_var: ContextVar[MonitoringTrigger | None] = ContextVar(
    "trigger",
    default=None,
)


def generate_correlation_id() -> str:
    return str(uuid4())


def get_request_id() -> str | None:
    return _request_id_var.get()


def get_correlation_id() -> str | None:
    return _correlation_id_var.get()


def get_trigger() -> MonitoringTrigger | None:
    return _trigger_var.get()


@contextmanager
def logging_context(
    *,
    request_id: str | None | _Unset = _UNSET,
    correlation_id: str | None | _Unset = _UNSET,
    trigger: MonitoringTrigger | None | _Unset = _UNSET,
) -> Generator[None]:
    request_token = (
        _request_id_var.set(request_id) if not isinstance(request_id, _Unset) else None
    )

    try:
        correlation_token = (
            _correlation_id_var.set(correlation_id)
            if not isinstance(correlation_id, _Unset)
            else None
        )

        try:
            trigger_token = (
                _trigger_var.set(trigger) if not isinstance(trigger, _Unset) else None
            )

            try:
                yield

            finally:
                if trigger_token is not None:
                    _trigger_var.reset(trigger_token)

        finally:
            if correlation_token is not None:
                _correlation_id_var.reset(
                    correlation_token,
                )

    finally:
        if request_token is not None:
            _request_id_var.reset(request_token)
