from datetime import datetime

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crud.utils import escape_like
from app.models.clients import Client, ClientInteraction
from app.models.employees import Employee


def _interaction_details_query() -> Select[tuple[ClientInteraction]]:
    return select(ClientInteraction).options(
        selectinload(ClientInteraction.created_by),
        selectinload(ClientInteraction.clients),
        selectinload(ClientInteraction.participants),
    )


async def get_clients_by_ids(
    session: AsyncSession,
    client_ids: set[int],
) -> list[Client]:
    if not client_ids:
        return []

    result = await session.scalars(
        select(Client).where(Client.client_id.in_(client_ids))
    )
    return list(result)


async def get_active_employees_by_ids(
    session: AsyncSession,
    employee_ids: set[int],
) -> list[Employee]:
    if not employee_ids:
        return []

    result = await session.scalars(
        select(Employee).where(
            Employee.employee_id.in_(employee_ids),
            Employee.is_active.is_(True),
        )
    )
    return list(result)


async def list_active_employees(
    session: AsyncSession,
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> list[Employee]:
    query = select(Employee).where(Employee.is_active.is_(True))
    if search is not None and search.strip():
        search_pattern = f"%{escape_like(search.strip())}%"
        query = query.where(
            or_(
                Employee.first_name.ilike(search_pattern, escape="\\"),
                Employee.last_name.ilike(search_pattern, escape="\\"),
            )
        )

    result = await session.scalars(
        query
        .order_by(Employee.last_name, Employee.first_name, Employee.employee_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_client_interactions(
    session: AsyncSession,
    *,
    client_id: int | None,
    participant_employee_id: int | None,
    interaction_type: str | None,
    project_id: int | None = None,
    limit: int,
    offset: int,
) -> list[ClientInteraction]:
    query = _interaction_details_query()
    if client_id is not None:
        query = query.where(
            ClientInteraction.clients.any(Client.client_id == client_id)
        )
    if participant_employee_id is not None:
        query = query.where(
            ClientInteraction.participants.any(
                Employee.employee_id == participant_employee_id
            )
        )
    if interaction_type is not None:
        query = query.where(
            ClientInteraction.interaction_type == interaction_type
        )
    if project_id is not None:
        query = query.where(ClientInteraction.project_id == project_id)

    result = await session.scalars(
        query
        .order_by(
            ClientInteraction.interaction_date.desc(),
            ClientInteraction.interaction_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_client_interaction(
    session: AsyncSession,
    interaction_id: int,
) -> ClientInteraction | None:
    return await session.scalar(
        _interaction_details_query().where(
            ClientInteraction.interaction_id == interaction_id
        )
    )


async def get_client_interaction_for_update(
    session: AsyncSession,
    interaction_id: int,
) -> ClientInteraction | None:
    return await session.scalar(
        _interaction_details_query()
        .where(ClientInteraction.interaction_id == interaction_id)
        .with_for_update()
    )


async def create_client_interaction(
    session: AsyncSession,
    *,
    created_by: Employee,
    interaction_type: str,
    notes: str,
    clients: list[Client],
    participants: list[Employee],
    project_id: int | None = None,
    interaction_date: datetime | None = None,
) -> ClientInteraction:
    interaction = ClientInteraction(
        created_by=created_by,
        project_id=project_id,
        interaction_type=interaction_type,
        notes=notes,
        clients=clients,
        participants=participants,
    )
    if interaction_date is not None:
        interaction.interaction_date = interaction_date
    session.add(interaction)
    await session.flush()
    return interaction
