from service_monitor.models import CheckResult, ServiceConfig
from service_monitor.protocols import ServiceChecker


def run_checks(
    checker: ServiceChecker, services: list[ServiceConfig]
) -> list[CheckResult]:
    return [checker.check(service) for service in services]
