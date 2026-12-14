from collections import Counter

from fastapi.routing import APIRoute

from service_monitor.api.routers.checks import (
    router as checks_router,
)
from service_monitor.api.routers.health import (
    router as health_router,
)
from service_monitor.api.routers.services import (
    router as services_router,
)


def test_no_duplicate_api_routes() -> None:
    registered_routes: list[tuple[str, str]] = []

    routers = [
        health_router,
        services_router,
        checks_router,
    ]

    for router in routers:
        for route in router.routes:
            if not isinstance(route, APIRoute):
                continue

            for method in route.methods or set():
                registered_routes.append((method, route.path))

    assert registered_routes, "No API routes found"

    counts = Counter(registered_routes)

    duplicates = {route: count for route, count in counts.items() if count > 1}

    assert not duplicates, f"Duplicate API routes found: {duplicates}"


def test_checks_post_route_registration() -> None:
    routes = [
        route
        for route in checks_router.routes
        if isinstance(route, APIRoute)
        and route.path == "/checks"
        and "POST" in (route.methods or set())
    ]

    assert len(routes) == 1

    assert routes[0].endpoint.__name__ == "create_check"
