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


def create_technology(
    session: AsyncSession,
    *,
    name: str,
    category: str,
    recommendation_guidelines: str | None,
) -> Technology:
    technology = Technology(
        name=name,
        category=category,
        recommendation_guidelines=recommendation_guidelines,
    )
    session.add(technology)
    return technology


async def get_technology(
    session: AsyncSession,
    technology_id: int,
) -> Technology | None:
    return await session.get(Technology, technology_id)


def update_technology(technology: Technology, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(technology, field, value)
