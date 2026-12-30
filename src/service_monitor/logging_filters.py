import logging
from typing import override

from service_monitor.logging_context import (
    get_correlation_id,
    get_request_id,
    get_trigger,
)


class ContextFilter(logging.Filter):
    @override
    def filter(
        self,
        record: logging.LogRecord,
    ) -> bool:
        context_fields = {
            "request_id": get_request_id(),
            "correlation_id": get_correlation_id(),
            "trigger": get_trigger(),
        }

        for field, value in context_fields.items():
            if value is not None and not hasattr(record, field):
                setattr(record, field, value)

        return True
