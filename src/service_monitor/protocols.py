from typing import Protocol

from service_monitor.models import CheckResult, Service, ServiceConfig


class ServiceChecker(Protocol):
    async def check(self, service: ServiceConfig) -> CheckResult: ...


class ServiceRepository(Protocol):
    async def get_all(
        self,
        *,
        active_only: bool = True,
    ) -> list[Service]: ...

    async def get_by_id(
        self,
        service_id: int,
    ) -> Service | None: ...

    async def get_by_name(
        self,
        name: str,
    ) -> Service | None: ...

    async def create(
        self,
        name: str,
        url: str,
    ) -> Service: ...

    async def update(
        self,
        service_id: int,
        *,
        name: str | None = None,
        url: str | None = None,
        is_active: bool | None = None,
    ) -> Service | None: ...
