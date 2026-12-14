from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.utils import escape_like
from app.models.clients import Client


async def list_clients(
    session: AsyncSession,
    *,
    status_filter: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> list[Client]:
    conditions = []
    if status_filter is not None:
        conditions.append(Client.status == status_filter)
    if search is not None and search.strip():
        search_pattern = f"%{escape_like(search.strip())}%"
        conditions.append(
            or_(
                Client.company_name.ilike(search_pattern, escape="\\"),
                Client.contact_person.ilike(search_pattern, escape="\\"),
                Client.contact_email.ilike(search_pattern, escape="\\"),
            )
        )

    result = await session.scalars(
        select(Client)
        .where(*conditions)
        .order_by(Client.company_name, Client.client_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_client(session: AsyncSession, client_id: int) -> Client | None:
    return await session.get(Client, client_id)


async def get_client_for_update(
    session: AsyncSession,
    client_id: int,
) -> Client | None:
    return await session.scalar(
        select(Client)
        .where(Client.client_id == client_id)
        .with_for_update()
    )


def create_client(
    session: AsyncSession,
    *,
    company_name: str,
    contact_person: str,
    contact_email: str,
    status: str,
) -> Client:
    client = Client(
        company_name=company_name,
        contact_person=contact_person,
        contact_email=contact_email,
        status=status,
    )
    session.add(client)
    return client


def update_client(client: Client, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(client, field, value)
