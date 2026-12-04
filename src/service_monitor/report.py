from statistics import mean

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from service_monitor.health import get_status_description
from service_monitor.models import Service


def print_service_table(services: list[Service]) -> None:
    console = Console()
    table = Table(title="Service Monitor")
    table.add_column("Service", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("HTTP", justify="right")
    table.add_column("Time", justify="right")

    for service in services:
        status = get_status_description(service["status"])
        color = "green" if status == "UP" else "red"
        table.add_row(
            service["name"],
            f"[{color}]{status}[/{color}]",
            f"{service['status'] or '-'}",
            f"{service['response_time']:,.2f} ms",
        )
    console.print(table)
    errors = [
        f"{service['name']}: {service['error']}"
        for service in services
        if service["error"]
    ]
    for error in errors:
        console.print(
            error,
            style="red",
            markup=False,
        )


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

    average_check_duration = mean(service["response_time"] for service in services)
    average_healthy_response_time = (
        mean(service["response_time"] for service in up_services)
        if up_services
        else None
    )
    healthy_response_time_text = (
        f"{average_healthy_response_time:,.2f} ms"
        if average_healthy_response_time is not None
        else "N/A"
    )
    slowest_service = max(services, key=lambda x: x["response_time"])
    check_success_rate = len(up_services) / len(services) * 100
    summary = (
        f"Total Services: {len(services)}\n"
        f"[green]UP: {len(up_services)}[/green]\n"
        f"[red]DOWN: {len(down_services)}[/red]\n"
        f"Failed Services: {failed_names or 'None'}\n"
        f"Average Check Duration: {average_check_duration:.2f} ms\n"
        f"Average Healthy Response: {healthy_response_time_text}\n"
        f"Slowest Check: {slowest_service['name']} "
        f"({slowest_service['response_time']:,.2f} ms)\n"
        f"Check Success Rate: {check_success_rate:.2f}%"
    )
    console.print(Panel(summary, title="Summary", expand=False))
