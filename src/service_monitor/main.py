import argparse
import asyncio
from time import perf_counter

import httpx

from service_monitor.checker import HttpServiceChecker, MockServiceChecker
from service_monitor.models import ServiceConfig
from service_monitor.report import print_service_table, print_summary
from service_monitor.runner import run_checks


async def async_main(max_concurrency: int = 5) -> None:
    services: list[ServiceConfig] = [
        ServiceConfig("Google", "https://google.com"),
        ServiceConfig("GitHub", "https://github.com"),
        ServiceConfig("HTTP 503", "https://httpbin.org/status/503"),
        ServiceConfig("Timeout Test", "https://httpbin.org/delay/10"),
        ServiceConfig("Invalid Domain", "https://example.invalid"),
    ]
    start = perf_counter()

    async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
        checker = HttpServiceChecker(client)
        results = await run_checks(
            checker,
            services,
            max_concurrency=max_concurrency,
        )

    elapsed = perf_counter() - start
    print(f"Total execution time: {elapsed:.2f} seconds")

    print_service_table(results)
    print_summary(results)


async def async_main_mock() -> None:
    services = [
        ServiceConfig(
            name=f"Service {i}",
            url=f"https://example.com/{i}",
        )
        for i in range(1, 11)
    ]

    checker = MockServiceChecker()
    for concurrency in [1, 2, 3, 5, 10]:
        start = perf_counter()

        await run_checks(
            checker,
            services,
            max_concurrency=concurrency,
        )

        elapsed = perf_counter() - start

        print(
            f"Concurrency: {concurrency:2d} |",
            f"Execution time: {elapsed:.2f} seconds",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Website and API monitoring platform")
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run concurrency benchmark",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Maximum concurrent checks (default: 5)",
    )
    args = parser.parse_args()

    if args.concurrency < 1:
        parser.error("--concurrency must be at least 1")

    if args.benchmark:
        asyncio.run(async_main_mock())
    else:
        asyncio.run(async_main(args.concurrency))


if __name__ == "__main__":
    main()
