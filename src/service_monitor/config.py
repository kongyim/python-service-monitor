from service_monitor.models import ServiceConfig


def get_services() -> list[ServiceConfig]:
    return [
        ServiceConfig("Google", "https://google.com"),
        ServiceConfig("GitHub", "https://github.com"),
        ServiceConfig(
            "HTTP 503",
            "https://httpbin.org/status/503",
        ),
        ServiceConfig(
            "Timeout Test",
            "https://httpbin.org/delay/10",
        ),
        ServiceConfig(
            "Invalid Domain",
            "https://example.invalid",
        ),
    ]
