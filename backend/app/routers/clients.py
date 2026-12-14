from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import clients as client_crud
from app.crud import client_interactions as interaction_crud
from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import require_admin_or_pm
from app.schemas.clients import (
    ClientCreateRequest,
    ClientInteractionCreateRequest,
    ClientInteractionResponse,
    ClientResponse,
    ClientStatus,
    ClientUpdateRequest,
    EmployeeReferenceResponse,
    InteractionType,
)


router = APIRouter(prefix="/clients", tags=["clients"])
interactions_router = APIRouter(
    prefix="/client-interactions",
    tags=["client-interactions"],
)


@router.post(
    "",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_client(
    payload: ClientCreateRequest,
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ClientResponse:
    client = client_crud.create_client(
        session,
        company_name=payload.company_name,
        contact_person=payload.contact_person,
        contact_email=str(payload.contact_email),
        status=payload.status,
    )
    await session.commit()
    return ClientResponse.model_validate(client)


@router.get("", response_model=list[ClientResponse])
async def list_clients(
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    status_filter: ClientStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ClientResponse]:
    clients = await client_crud.list_clients(
        session,
        status_filter=status_filter,
        search=search,
        limit=limit,
        offset=offset,
    )
    return [ClientResponse.model_validate(client) for client in clients]


@router.get("/{client_id}", response_model=ClientResponse)
async def get_client(
    client_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ClientResponse:
    client = await client_crud.get_client(session, client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )
    return ClientResponse.model_validate(client)


@router.patch("/{client_id}", response_model=ClientResponse)
async def update_client(
    payload: ClientUpdateRequest,
    client_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ClientResponse:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one client field must be provided",
        )
    if any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Client fields cannot be null",
        )

    client = await client_crud.get_client_for_update(session, client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )

    client_crud.update_client(client, changes)
    await session.commit()
    return ClientResponse.model_validate(client)


@interactions_router.post(
    "",
    response_model=ClientInteractionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_interaction(
    payload: ClientInteractionCreateRequest,
    employee: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ClientInteractionResponse:
    client_ids = set(payload.client_ids)
    clients = await interaction_crud.get_clients_by_ids(session, client_ids)
    if len(clients) != len(client_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more client IDs do not exist",
        )

    participant_employee_ids = set(payload.participant_employee_ids)
    participants = await interaction_crud.get_active_employees_by_ids(
        session,
        participant_employee_ids,
    )
    if len(participants) != len(participant_employee_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more participant employee IDs do not exist or are inactive",
        )

    interaction = await interaction_crud.create_client_interaction(
        session,
        created_by=employee,
        interaction_type=payload.interaction_type,
        notes=payload.notes,
        clients=clients,
        participants=participants,
    )
    await session.commit()
    return ClientInteractionResponse.model_validate(interaction)


@interactions_router.get(
    "",
    response_model=list[ClientInteractionResponse],
)
async def list_all_interactions(
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    client_id: int | None = Query(
        default=None,
        ge=1,
        le=MAX_POSTGRES_INTEGER,
    ),
    participant_employee_id: int | None = Query(
        default=None,
        ge=1,
        le=MAX_POSTGRES_INTEGER,
    ),
    interaction_type: InteractionType | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ClientInteractionResponse]:
    interactions = await interaction_crud.list_client_interactions(
        session,
        client_id=client_id,
        participant_employee_id=participant_employee_id,
        interaction_type=interaction_type,
        limit=limit,
        offset=offset,
    )
    return [
        ClientInteractionResponse.model_validate(interaction)
        for interaction in interactions
    ]


@interactions_router.get(
    "/participants",
    response_model=list[EmployeeReferenceResponse],
)
async def list_interaction_participants(
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EmployeeReferenceResponse]:
    employees = await interaction_crud.list_active_employees(
        session,
        search=search,
        limit=limit,
        offset=offset,
    )
    return [
        EmployeeReferenceResponse.model_validate(employee)
        for employee in employees
    ]


@interactions_router.get(
    "/{interaction_id}",
    response_model=ClientInteractionResponse,
)
async def get_interaction(
    interaction_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ClientInteractionResponse:
    interaction = await interaction_crud.get_client_interaction(
        session,
        interaction_id,
    )
    if interaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client interaction not found",
        )
    return ClientInteractionResponse.model_validate(interaction)


@router.get(
    "/{client_id}/interactions",
    response_model=list[ClientInteractionResponse],
)
async def list_interactions(
    client_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    interaction_type: InteractionType | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ClientInteractionResponse]:
    client = await client_crud.get_client(session, client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )

    interactions = await interaction_crud.list_client_interactions(
        session,
        client_id=client_id,
        participant_employee_id=None,
        interaction_type=interaction_type,
        limit=limit,
        offset=offset,
    )
    return [
        ClientInteractionResponse.model_validate(interaction)
        for interaction in interactions
    ]


