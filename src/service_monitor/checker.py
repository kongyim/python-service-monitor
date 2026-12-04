from time import perf_counter

import httpx

from service_monitor.models import CheckResult, ServiceConfig


class HttpServcieChecker:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def check(self, service: ServiceConfig) -> CheckResult:
        start = perf_counter()
        status_code: int | None = None
        error: str | None = None
        try:
            response = await self._client.get(service.url)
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
