import asyncio
from time import perf_counter

import httpx

from service_monitor.checker import HttpServcieChecker
from service_monitor.models import ServiceConfig
from service_monitor.report import print_service_table, print_summary
from service_monitor.runner import run_checks


async def async_main() -> None:
    services: list[ServiceConfig] = [
        ServiceConfig("Google", "https://google.com"),
        ServiceConfig("GitHub", "https://github.com"),
        ServiceConfig("HTTP 503", "https://httpbin.org/status/503"),
        ServiceConfig("Timeout Test", "https://httpbin.org/delay/10"),
        ServiceConfig("Invalid Domain", "https://example.invalid"),
    ]
    start = perf_counter()

    async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
        checker = HttpServcieChecker(client)
        results = await run_checks(checker, services)

    elapsed = perf_counter() - start
    print(f"Total execution time: {elapsed:.2f} seconds")

    print_service_table(results)
    print_summary(results)


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
