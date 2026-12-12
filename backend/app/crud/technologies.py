from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Technology


async def list_technologies(session: AsyncSession) -> list[Technology]:
    result = await session.scalars(
        select(Technology).order_by(Technology.category, Technology.name)
    )
    return list(result)


async def get_technologies_by_ids(
    session: AsyncSession,
    technology_ids: set[int],
) -> list[Technology]:
    if not technology_ids:
        return []

    result = await session.scalars(
        select(Technology).where(Technology.technology_id.in_(technology_ids))
    )
    return list(result)
