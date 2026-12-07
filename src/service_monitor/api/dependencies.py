from typing import Annotated

import httpx
from fastapi import Depends, Request

from service_monitor.checker import HttpServiceChecker
from service_monitor.protocols import ServiceChecker


def get_http_client(
    request: Request,
) -> httpx.AsyncClient:
    client: httpx.AsyncClient = request.app.state.http_client
    return client


HttpClientDep = Annotated[
    httpx.AsyncClient,
    Depends(get_http_client),
]


def get_checker(
    client: HttpClientDep,
) -> ServiceChecker:
    return HttpServiceChecker(client)


CheckerDep = Annotated[
    ServiceChecker,
    Depends(get_checker),
]
