from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.crud import clients as client_crud
from app.crud import projects as project_crud
from app.crud import technologies as technology_crud
from app.db.database import get_db
from app.models.employees import Employee, Technology
from app.models.projects import ProjectMember, ProjectTechRecommendation
from app.routers.auth import (
    WORKER_ROLES,
    get_current_employee,
    require_admin_or_pm,
)
from app.schemas.projects import (
    ProjectCreateRequest,
    ProjectEmployeeResponse,
    ProjectMemberCreateRequest,
    ProjectMemberResponse,
    ProjectMemberUpdateRequest,
    ProjectResponse,
    ProjectStatus,
    ProjectTechnologyCreateRequest,
    ProjectTechnologyReferenceResponse,
    ProjectTechnologyResponse,
    ProjectTechnologyUpdateRequest,
    ProjectUpdateRequest,
)
from app.services import projects as project_service
from app.services.projects import ProjectMemberCannotBeRemovedError


router = APIRouter(prefix="/projects", tags=["projects"])
me_projects_router = APIRouter(tags=["projects"])


@me_projects_router.get("/me/projects", response_model=list[ProjectResponse])
async def list_my_projects(
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectResponse]:
    projects = await project_crud.list_employee_projects(
        session,
        employee.employee_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return [ProjectResponse.model_validate(project) for project in projects]


def _member_response(
    member: ProjectMember,
    employee: Employee,
) -> ProjectMemberResponse:
    return ProjectMemberResponse(
        project_id=member.project_id,
        employee_id=member.employee_id,
        employee=ProjectEmployeeResponse.model_validate(employee),
        project_role=member.project_role,
        allocation_percentage=member.allocation_percentage,
    )


def _technology_response(
    recommendation: ProjectTechRecommendation,
    technology: Technology,
) -> ProjectTechnologyResponse:
    return ProjectTechnologyResponse(
        project_id=recommendation.project_id,
        technology_id=recommendation.technology_id,
        technology=ProjectTechnologyReferenceResponse.model_validate(technology),
        architect_notes=recommendation.architect_notes,
        reference_url=recommendation.reference_url,
    )


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(
    payload: ProjectCreateRequest,
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    client = await client_crud.get_client_for_update(session, payload.client_id)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Client ID does not exist",
        )
    if client.status == "INACTIVE":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Projects cannot be created for inactive clients",
        )

    manager = await project_crud.get_active_project_manager(
        session,
        payload.manager_id,
    )
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Project manager must be an active administrator or project manager",
        )

    project = project_crud.create_project(
        session,
        **payload.model_dump(),
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Project could not be created because its data conflicts with the database",
        ) from error

    return ProjectResponse.model_validate(project)


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    client_id: int | None = Query(default=None, ge=1, le=MAX_POSTGRES_INTEGER),
    manager_id: int | None = Query(default=None, ge=1, le=MAX_POSTGRES_INTEGER),
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectResponse]:
    projects = await project_crud.list_projects(
        session,
        client_id=client_id,
        manager_id=manager_id,
        status_filter=status_filter,
        search=search,
        limit=limit,
        offset=offset,
    )
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    project = await project_crud.get_project(session, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    payload: ProjectUpdateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one project field must be provided",
        )
    if any(
        value is None
        for field, value in changes.items()
        if field not in {"description", "estimated_hours"}
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only description and estimated_hours can be null",
        )

    project = await project_crud.get_project_for_update(session, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if payload.client_id is not None:
        client = await client_crud.get_client_for_update(
            session,
            payload.client_id,
        )
        if client is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Client ID does not exist",
            )
        if client.status == "INACTIVE":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Projects cannot be assigned to inactive clients",
            )
    if payload.manager_id is not None:
        manager = await project_crud.get_active_project_manager(
            session,
            payload.manager_id,
        )
        if manager is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Project manager must be an active administrator or project manager",
            )

    effective_start_date = payload.start_date or project.start_date
    effective_deadline = payload.deadline or project.deadline
    if effective_start_date > effective_deadline:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Project start date must not be after its deadline",
        )

    target_status = payload.status or project.status
    if (
        project.status not in project_crud.ALLOCATION_COUNTED_PROJECT_STATUSES
        and target_status in project_crud.ALLOCATION_COUNTED_PROJECT_STATUSES
    ):
        member_allocations = await project_crud.list_project_member_allocations(
            session,
            project_id,
        )
        await project_crud.lock_employees_for_update(
            session,
            {employee_id for employee_id, _ in member_allocations},
        )
        for employee_id, allocation in member_allocations:
            existing_allocation = await project_crud.get_employee_allocation_total(
                session,
                employee_id,
                excluding_project_id=project_id,
            )
            if existing_allocation + allocation > 100:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Activating this project would exceed the 100% "
                        f"allocation limit for employee {employee_id}"
                    ),
                )

    project_crud.update_project(project, changes)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Project could not be updated because its data conflicts with the database",
        ) from error

    return ProjectResponse.model_validate(project)


@router.get(
    "/{project_id}/members",
    response_model=list[ProjectMemberResponse],
)
async def list_project_members(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[ProjectMemberResponse]:
    if await project_crud.get_project(session, project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    members = await project_crud.list_project_members(session, project_id)
    return [_member_response(member, employee) for member, employee in members]


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_member(
    payload: ProjectMemberCreateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectMemberResponse:
    project = await project_crud.get_project_for_update(session, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    employee = await project_crud.get_active_employee_for_update(
        session,
        payload.employee_id,
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee ID does not exist or the employee is inactive",
        )
    if await project_crud.get_project_member(
        session,
        project_id,
        payload.employee_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Employee is already assigned to this project",
        )

    if project.status in project_crud.ALLOCATION_COUNTED_PROJECT_STATUSES:
        existing_allocation = await project_crud.get_employee_allocation_total(
            session,
            payload.employee_id,
        )
        if existing_allocation + payload.allocation_percentage > 100:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Adding this project allocation would exceed the "
                    "employee's 100% allocation limit"
                ),
            )

    member = project_crud.add_project_member(
        session,
        project_id=project_id,
        employee_id=payload.employee_id,
        project_role=payload.project_role,
        allocation_percentage=payload.allocation_percentage,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Employee could not be assigned to this project",
        ) from error

    return _member_response(member, employee)


@router.patch(
    "/{project_id}/members/{employee_id}",
    response_model=ProjectMemberResponse,
)
async def update_project_member(
    payload: ProjectMemberUpdateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectMemberResponse:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one project member field must be provided",
        )
    if any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Project member fields cannot be null",
        )

    project = await project_crud.get_project_for_update(session, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    member = await project_crud.get_project_member(
        session,
        project_id,
        employee_id,
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project member not found",
        )
    employee = await project_crud.get_employee_for_update(session, employee_id)
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    requested_allocation = payload.allocation_percentage
    if (
        requested_allocation is not None
        and project.status in project_crud.ALLOCATION_COUNTED_PROJECT_STATUSES
    ):
        existing_allocation = await project_crud.get_employee_allocation_total(
            session,
            employee_id,
            excluding_project_id=project_id,
        )
        if existing_allocation + requested_allocation > 100:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Updating this project allocation would exceed the "
                    "employee's 100% allocation limit"
                ),
            )

    project_crud.update_project_member(member, changes)
    await session.commit()
    return _member_response(member, employee)


@router.delete(
    "/{project_id}/members/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_project_member(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    project = await project_crud.get_project_for_update(session, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    member = await project_crud.get_project_member(
        session,
        project_id,
        employee_id,
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project member not found",
        )
    try:
        await project_service.ensure_project_member_can_be_removed(
            session,
            project_id,
            employee_id,
        )
    except ProjectMemberCannotBeRemovedError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        ) from error
    await session.delete(member)
    await session.commit()


@router.get(
    "/{project_id}/technologies",
    response_model=list[ProjectTechnologyResponse],
)
async def list_project_technologies(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    current_employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[ProjectTechnologyResponse]:
    if await project_crud.get_project(session, project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if current_employee.system_role in WORKER_ROLES:
        member = await project_crud.get_project_member(
            session,
            project_id,
            current_employee.employee_id,
        )
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You must be a member of this project to view its technology recommendations",
            )

    recommendations = await project_crud.list_project_technologies(
        session,
        project_id,
    )
    return [
        _technology_response(recommendation, technology)
        for recommendation, technology in recommendations
    ]


@router.post(
    "/{project_id}/technologies",
    response_model=ProjectTechnologyResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_technology(
    payload: ProjectTechnologyCreateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectTechnologyResponse:
    if await project_crud.get_project(session, project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    technologies = await technology_crud.get_technologies_by_ids(
        session,
        {payload.technology_id},
    )
    if not technologies:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Technology ID does not exist",
        )
    if await project_crud.get_project_technology(
        session,
        project_id,
        payload.technology_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Technology is already recommended for this project",
        )

    recommendation = project_crud.add_project_technology(
        session,
        project_id=project_id,
        technology_id=payload.technology_id,
        architect_notes=payload.architect_notes,
        reference_url=payload.reference_url,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Technology could not be recommended for this project",
        ) from error

    return _technology_response(recommendation, technologies[0])


@router.patch(
    "/{project_id}/technologies/{technology_id}",
    response_model=ProjectTechnologyResponse,
)
async def update_project_technology(
    payload: ProjectTechnologyUpdateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    technology_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectTechnologyResponse:
    if (
        "architect_notes" not in payload.model_fields_set
        and "reference_url" not in payload.model_fields_set
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one recommendation field must be provided",
        )

    recommendation = await project_crud.get_project_technology(
        session,
        project_id,
        technology_id,
    )
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project technology recommendation not found",
        )
    technologies = await technology_crud.get_technologies_by_ids(
        session,
        {technology_id},
    )
    if not technologies:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Technology not found",
        )

    if "architect_notes" in payload.model_fields_set:
        recommendation.architect_notes = payload.architect_notes
    if "reference_url" in payload.model_fields_set:
        recommendation.reference_url = payload.reference_url
    await session.commit()
    return _technology_response(recommendation, technologies[0])


@router.delete(
    "/{project_id}/technologies/{technology_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_project_technology(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    technology_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    recommendation = await project_crud.get_project_technology(
        session,
        project_id,
        technology_id,
    )
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project technology recommendation not found",
        )
    await session.delete(recommendation)
    await session.commit()
