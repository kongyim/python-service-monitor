from time import perf_counter

import httpx

from service_monitor.models import Service, ServiceConfig


def check_service(client: httpx.Client, service: ServiceConfig) -> Service:
    start = perf_counter()
    status: int | None = None
    error: str | None = None
    try:
        response = client.get(service["url"])
        status = response.status_code
    except httpx.TimeoutException:
        error = "Request timed out"
    except httpx.RequestError as exc:
        error = str(exc)

    response_time = (perf_counter() - start) * 1000

    return {
        "name": service["name"],
        "url": service["url"],
        "status": status,
        "response_time": response_time,
        "error": error,
    }
