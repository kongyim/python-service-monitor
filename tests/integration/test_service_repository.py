from datetime import timedelta

import pytest
from psycopg.errors import UniqueViolation
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.db.errors import (
    is_duplicate_service_name,
)
from service_monitor.db.models import ServiceORM
from service_monitor.models import Service
from service_monitor.repositories.services import (
    SqlAlchemyServiceRepository,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def repository(
    db_session: AsyncSession,
) -> SqlAlchemyServiceRepository:
    return SqlAlchemyServiceRepository(db_session)


async def test_create_service(
    repository: SqlAlchemyServiceRepository,
) -> None:
    service = await repository.create(
        name="Google",
        url="https://google.com",
    )

    assert isinstance(service, Service)

    assert service.id > 0
    assert service.name == "Google"
    assert service.url == "https://google.com"
    assert service.is_active is True


async def test_create_service_timestamps(
    repository: SqlAlchemyServiceRepository,
) -> None:
    service = await repository.create(
        name="Google",
        url="https://google.com",
    )

    assert service.created_at.tzinfo is not None
    assert service.updated_at.tzinfo is not None

    assert service.created_at.utcoffset() is not None
    assert service.updated_at.utcoffset() is not None

    assert service.created_at == service.updated_at


async def test_created_service_is_persisted(
    repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    service = await repository.create(
        name="Google",
        url="https://google.com",
    )

    statement = select(
        ServiceORM.name,
        ServiceORM.url,
        ServiceORM.is_active,
    ).where(ServiceORM.id == service.id)

    result = await db_session.execute(statement)

    row = result.one()

    assert row.name == "Google"
    assert row.url == "https://google.com"
    assert row.is_active is True


async def test_get_all_empty(
    repository: SqlAlchemyServiceRepository,
) -> None:
    services = await repository.get_all()

    assert services == []


async def test_get_all_services(
    repository: SqlAlchemyServiceRepository,
) -> None:
    google = await repository.create(
        "Google",
        "https://google.com",
    )

    github = await repository.create(
        "GitHub",
        "https://github.com",
    )

    services = await repository.get_all()

    assert len(services) == 2

    assert [service.id for service in services] == [
        google.id,
        github.id,
    ]


async def test_get_active_services_only(
    repository: SqlAlchemyServiceRepository,
) -> None:
    google = await repository.create(
        "Google",
        "https://google.com",
    )

    github = await repository.create(
        "GitHub",
        "https://github.com",
    )

    await repository.update(
        github.id,
        is_active=False,
    )

    services = await repository.get_all()

    assert len(services) == 1
    assert services[0].id == google.id


async def test_get_all_including_inactive(
    repository: SqlAlchemyServiceRepository,
) -> None:
    google = await repository.create(
        "Google",
        "https://google.com",
    )

    github = await repository.create(
        "GitHub",
        "https://github.com",
    )

    await repository.update(
        github.id,
        is_active=False,
    )

    services = await repository.get_all(
        active_only=False,
    )

    assert len(services) == 2

    assert services[0].id == google.id
    assert services[0].is_active is True

    assert services[1].id == github.id
    assert services[1].is_active is False


async def test_get_service_by_id(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    stored = await repository.get_by_id(created.id)

    assert stored is not None
    assert stored == created


async def test_get_service_by_id_not_found(
    repository: SqlAlchemyServiceRepository,
) -> None:
    service = await repository.get_by_id(999999)

    assert service is None


async def test_get_service_by_name(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    stored = await repository.get_by_name("Google")

    assert stored == created


async def test_get_service_by_name_not_found(
    repository: SqlAlchemyServiceRepository,
) -> None:
    service = await repository.get_by_name("Nonexistent Service")

    assert service is None


async def test_update_service_name(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    updated = await repository.update(
        created.id,
        name="Google Updated",
    )

    assert updated is not None

    assert updated.id == created.id
    assert updated.name == "Google Updated"
    assert updated.url == created.url
    assert updated.is_active == created.is_active


async def test_update_service_url(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    updated = await repository.update(
        created.id,
        url="https://www.google.com",
    )

    assert updated is not None

    assert updated.name == created.name
    assert updated.url == "https://www.google.com"
    assert updated.is_active is True


async def test_update_multiple_fields(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    updated = await repository.update(
        created.id,
        name="Example",
        url="https://example.com",
        is_active=False,
    )

    assert updated is not None

    assert updated.id == created.id
    assert updated.name == "Example"
    assert updated.url == "https://example.com"
    assert updated.is_active is False


async def test_update_service_not_found(
    repository: SqlAlchemyServiceRepository,
) -> None:
    updated = await repository.update(
        999999,
        name="Updated",
    )

    assert updated is None


async def test_updated_service_is_persisted(
    repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    updated = await repository.update(
        created.id,
        name="Google Updated",
    )

    assert updated is not None

    db_session.expunge_all()

    stored = await repository.get_by_id(created.id)

    assert stored is not None
    assert stored.name == "Google Updated"
    assert stored == updated


async def test_soft_delete_service(
    repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    updated = await repository.update(
        created.id,
        is_active=False,
    )

    assert updated is not None
    assert updated.is_active is False

    active_services = await repository.get_all()

    assert active_services == []

    count = await db_session.scalar(select(func.count()).select_from(ServiceORM))

    assert count == 1


async def test_reactivate_service(
    repository: SqlAlchemyServiceRepository,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    await repository.update(
        created.id,
        is_active=False,
    )

    reactivated = await repository.update(
        created.id,
        is_active=True,
    )

    assert reactivated is not None
    assert reactivated.is_active is True

    services = await repository.get_all()

    assert len(services) == 1
    assert services[0].id == created.id


async def test_duplicate_service_name(
    repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    await repository.create(
        "Google",
        "https://google.com",
    )

    with pytest.raises(IntegrityError) as exc_info:
        async with db_session.begin_nested():
            await repository.create(
                "Google",
                "https://example.com",
            )

    error = exc_info.value

    assert isinstance(
        error.orig,
        UniqueViolation,
    )

    assert error.orig.sqlstate == "23505"

    assert is_duplicate_service_name(error)

    services = await repository.get_all()

    assert len(services) == 1
    assert services[0].name == "Google"

    github = await repository.create(
        "GitHub",
        "https://github.com",
    )

    assert github.id > 0

    services = await repository.get_all()

    assert len(services) == 2


async def test_update_service_timestamp(
    repository: SqlAlchemyServiceRepository,
    db_session: AsyncSession,
) -> None:
    created = await repository.create(
        "Google",
        "https://google.com",
    )

    old_timestamp = created.updated_at - timedelta(days=1)

    await db_session.execute(
        text("""
            UPDATE services
            SET updated_at = :updated_at
            WHERE id = :service_id
            """),
        {
            "updated_at": old_timestamp,
            "service_id": created.id,
        },
    )

    db_session.expunge_all()

    updated = await repository.update(
        created.id,
        name="Google Updated",
    )

    assert updated is not None

    assert updated.created_at == created.created_at

    assert updated.updated_at > old_timestamp

    assert updated.updated_at >= updated.created_at
