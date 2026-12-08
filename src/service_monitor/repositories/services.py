import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.models import ServiceORM
from service_monitor.models import Service


class SqlAlchemyServiceRepository:
    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self._session = session

    @staticmethod
    def _to_domain(service: ServiceORM) -> Service:
        return Service(
            id=service.id,
            name=service.name,
            url=service.url,
            is_active=service.is_active,
            created_at=service.created_at,
            updated_at=service.updated_at,
        )

    async def get_all(
        self,
        *,
        active_only: bool = True,
    ) -> list[Service]:
        statement = select(ServiceORM)

        if active_only:
            statement = statement.where(
                ServiceORM.is_active.is_(True),
            )
        statement = statement.order_by(
            ServiceORM.id,
        )
        result = await self._session.scalars(
            statement,
        )
        return [self._to_domain(service) for service in result.all()]

    async def get_by_id(
        self,
        service_id: int,
    ) -> Service | None:
        service = await self._session.get(
            ServiceORM,
            service_id,
        )

        if service is None:
            return None

        return self._to_domain(service)

    async def get_by_name(
        self,
        name: str,
    ) -> Service | None:
        statement = select(ServiceORM).where(
            ServiceORM.name == name,
        )

        result = await self._session.scalars(
            statement,
        )

        service = result.one_or_none()

        if service is None:
            return None

        return self._to_domain(service)

    async def create(
        self,
        name: str,
        url: str,
    ) -> Service:
        service = ServiceORM(
            name=name,
            url=url,
        )
        self._session.add(service)

        await self._session.flush()
        await self._session.refresh(service)

        return self._to_domain(service)

    async def update(
        self,
        service_id: int,
        *,
        name: str | None = None,
        url: str | None = None,
        is_active: bool | None = None,
    ) -> Service | None:
        service = await self._session.get(ServiceORM, service_id)

        if service is None:
            return None
        if name is not None:
            service.name = name

        if url is not None:
            service.url = url

        if is_active is not None:
            service.is_active = is_active

        await self._session.flush()
        await self._session.refresh(service)

        return self._to_domain(service)


class HttpServiceChecker:
    def __init__(
        self,
        client: httpx.AsyncClient,
    ) -> None:
        self._client = client
