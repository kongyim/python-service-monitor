from service_monitor.models import Service
from service_monitor.report import print_service_table, print_summary


def main() -> None:
    services: list[Service] = [
        {"name": "Google", "status": 200, "response_time": 120},
        {"name": "GitHub", "status": 200, "response_time": 250},
        {"name": "My API", "status": 503, "response_time": 1500},
        {"name": "Payment API", "status": 500, "response_time": 800},
        {"name": "OpenAI", "status": 200, "response_time": 180},
    ]
    print_service_table(services)
    print_summary(services)


if __name__ == "__main__":
    main()
