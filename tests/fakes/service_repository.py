from dataclasses import replace
from datetime import UTC, datetime

from service_monitor.models import Service


class FakeServiceRepository:
    def __init__(
        self,
        services: list[Service] | None = None,
    ) -> None:
        self._services = {service.id: service for service in (services or [])}

        self._next_id = (
            max(
                self._services,
                default=0,
            )
            + 1
        )

    async def get_all(
        self,
        *,
        active_only: bool = True,
    ) -> list[Service]:
        return [
            service
            for service in self._services.values()
            if not active_only or service.is_active
        ]

    async def get_by_id(self, service_id: int) -> Service | None:
        return self._services.get(service_id)

    async def get_by_name(
        self,
        name: str,
    ) -> Service | None:
        return next(
            (service for service in self._services.values() if service.name == name),
            None,
        )

    async def create(
        self,
        name: str,
        url: str,
    ) -> Service:
        now = datetime.now(UTC)

        service = Service(
            id=self._next_id,
            name=name,
            url=url,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self._services[service.id] = service
        self._next_id += 1

        return service

    async def update(
        self,
        service_id: int,
        *,
        name: str | None = None,
        url: str | None = None,
        is_active: bool | None = None,
    ) -> Service | None:
        service = await self.get_by_id(service_id)

        if service is None:
            return None

        updated_service = replace(
            service,
            name=name if name is not None else service.name,
            url=url if url is not None else service.url,
            is_active=(is_active if is_active is not None else service.is_active),
            updated_at=datetime.now(UTC),
        )
        self._services[service_id] = updated_service

        return updated_service
