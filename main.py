from statistics import mean
from typing import Literal, TypedDict

from rich.console import Console
from rich.panel import Panel
from rich.table import Table


class Service(TypedDict):
    name: str
    status: int
    response_time: int


def get_status_description(status_code: int) -> Literal["UP", "DOWN"]:
    return "UP" if 200 <= status_code < 300 else "DOWN"


def print_service_table(services: list[Service]) -> None:
    console = Console()
    table = Table(title="Service Monitor")
    table.add_column("Service", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Response Time", justify="right")

    for service in services:
        status = get_status_description(service["status"])
        color = "green" if status == "UP" else "red"
        table.add_row(
            service["name"],
            f"[{color}]{status}[/{color}]",
            f"{service['response_time']:,} ms",
        )
    console.print(table)


def print_summary(services: list[Service]) -> None:
    console = Console()
    if not services:
        console.print(Panel("No services available", title="Summary", expand=False))
        return
    up_services = [
        service
        for service in services
        if get_status_description(service["status"]) == "UP"
    ]
    down_services = [
        service
        for service in services
        if get_status_description(service["status"]) == "DOWN"
    ]
    failed_names = ", ".join(service["name"] for service in down_services)

    average_response_time = mean(service["response_time"] for service in services)
    slowest_service = max(services, key=lambda x: x["response_time"])
    summary = (
        f"Total Services: {len(services)}\n"
        f"[green]UP: {len(up_services)}[/green]\n"
        f"[red]DOWN: {len(down_services)}[/red]\n"
        f"Failed Services: {failed_names or 'None'}\n"
        f"Average response Time: {average_response_time:.2f} ms\n"
        f"Slowest service: {slowest_service['name']} "
        f"({slowest_service['response_time']:,} ms)"
    )
    console.print(Panel(summary, title="Summary", expand=False))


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
