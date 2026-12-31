from collections.abc import Callable

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from service_monitor.models import Page


async def paginate[Model, Item](
    session: AsyncSession,
    statement: Select[Model],
    to_domain: Callable[[Model], Item],
    *,
    offset: int,
    limit: int,
) -> Page[Item]:
    """Page a single-entity query, retaining totals even past the last page."""
    if offset < 0:
        raise ValueError("offset must be non-negative")
    if limit < 1:
        raise ValueError("limit must be at least 1")

    count = select(func.count()).select_from(statement.order_by(None).subquery())
    total = await session.scalar(count)
    records = await session.scalars(statement.offset(offset).limit(limit))
    return Page(
        items=[to_domain(record) for record in records],
        total=total or 0,
        offset=offset,
        limit=limit,
    )
