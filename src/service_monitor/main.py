from time import perf_counter

import httpx

from service_monitor.checker import check_service
from service_monitor.models import ServiceConfig
from service_monitor.report import print_service_table, print_summary


def main() -> None:
    services: list[ServiceConfig] = [
        {"name": "Google", "url": "https://google.com"},
        {"name": "GitHub", "url": "https://github.com"},
        {"name": "HTTP 503", "url": "https://httpbin.org/status/503"},
        {"name": "Timeout Test", "url": "https://httpbin.org/delay/10"},
        {"name": "Invalid Domain", "url": "https://example.invalid"},
    ]
    start = perf_counter()
    with httpx.Client(timeout=5.0, follow_redirects=True) as client:
        results = [check_service(client, service) for service in services]
    elapsed = perf_counter() - start
    print(f"Total execution time: {elapsed:.2f} seconds")

    print_service_table(results)
    print_summary(results)


if __name__ == "__main__":
    main()
