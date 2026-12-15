class MonitoringBusyError(Exception):
    """Raised when a monitoring run is already in progress."""


class MonitoringShuttingDownError(Exception):
    """Raised when monitoring is shutting down."""
