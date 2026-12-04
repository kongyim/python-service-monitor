from typing import TypedDict


class ServiceConfig(TypedDict):
    name: str
    url: str


class Service(TypedDict):
    name: str
    url: str
    status: int | None
    response_time: float
    error: str | None
