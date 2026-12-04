from time import perf_counter

import httpx

from service_monitor.models import CheckResult, ServiceConfig


def check_service(client: httpx.Client, service: ServiceConfig) -> CheckResult:
    start = perf_counter()
    status_code: int | None = None
    error: str | None = None
    try:
        response = client.get(service.url)
        status_code = response.status_code
    except httpx.TimeoutException:
        error = "Request timed out"
    except httpx.RequestError as exc:
        error = str(exc)

    response_time = (perf_counter() - start) * 1000

    return CheckResult(
        name=service.name,
        url=service.url,
        status_code=status_code,
        response_time=response_time,
        error=error,
    )
