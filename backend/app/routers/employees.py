from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.constants import MAX_POSTGRES_INTEGER
from app.crud import employees as employee_crud
from app.crud import projects as project_crud
from app.crud import technologies as technology_crud
from app.db.database import get_db
from app.models.auth_tokens import RefreshToken
from app.models.employees import Employee, EmployeeSkill
from app.models.projects import Project, ProjectMember
from app.routers.auth import (
    WORKER_ROLES,
    get_current_employee,
    require_admin,
    require_admin_or_pm,
)
from app.schemas.auth import (
    EmployeeCompetencySearchResponse,
    EmployeeResponse,
    EmployeeSkillResponse,
    EmployeeSkillsUpdateRequest,
    EmployeeStatusUpdateRequest,
    EmployeeUpdateRequest,
    SystemRole,
)


router = APIRouter(tags=["employees"])


async def _lock_active_admins(session: AsyncSession) -> list[int]:
    result = await session.scalars(
        select(Employee.employee_id)
        .where(
            Employee.system_role == "ADMIN",
            Employee.is_active.is_(True),
        )
        .order_by(Employee.employee_id)
        .with_for_update()
    )
    return list(result)


@router.get("/me/skills", response_model=list[EmployeeSkillResponse])
async def get_my_skills(
    current_employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeSkillResponse]:
    employee = await employee_crud.get_employee_by_id_with_skills(
        session,
        current_employee.employee_id,
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )
    return [EmployeeSkillResponse.model_validate(skill) for skill in employee.skills]


@router.put("/me/skills", response_model=list[EmployeeSkillResponse])
async def replace_my_skills(
    payload: EmployeeSkillsUpdateRequest,
    current_employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeSkillResponse]:
    return await _replace_employee_skills(
        session,
        current_employee.employee_id,
        payload,
    )


@router.patch("/me/skills", response_model=list[EmployeeSkillResponse])
async def upsert_my_skills(
    payload: EmployeeSkillsUpdateRequest,
    current_employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeSkillResponse]:
    if not payload.skills:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one skill must be provided",
        )

    employee = await session.scalar(
        select(Employee)
        .options(selectinload(Employee.skills).selectinload(EmployeeSkill.technology))
        .where(Employee.employee_id == current_employee.employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    technology_ids = {skill.technology_id for skill in payload.skills}
    technologies = await technology_crud.get_technologies_by_ids(
        session,
        technology_ids,
    )
    technologies_by_id = {
        technology.technology_id: technology for technology in technologies
    }
    if len(technologies_by_id) != len(technology_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more technology IDs do not exist",
        )

    existing_by_tech_id = {
        skill.technology_id: skill for skill in employee.skills
    }
    for skill in payload.skills:
        existing = existing_by_tech_id.get(skill.technology_id)
        if existing is not None:
            existing.proficiency_level = skill.proficiency_level
        else:
            employee.skills.append(
                EmployeeSkill(
                    technology=technologies_by_id[skill.technology_id],
                    proficiency_level=skill.proficiency_level,
                )
            )

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The employee skills could not be updated",
        ) from error

    return [EmployeeSkillResponse.model_validate(skill) for skill in employee.skills]


async def _replace_employee_skills(
    session: AsyncSession,
    employee_id: int,
    payload: EmployeeSkillsUpdateRequest,
) -> list[EmployeeSkillResponse]:
    employee = await session.scalar(
        select(Employee)
        .options(selectinload(Employee.skills).selectinload(EmployeeSkill.technology))
        .where(Employee.employee_id == employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    technology_ids = {skill.technology_id for skill in payload.skills}
    technologies = await technology_crud.get_technologies_by_ids(
        session,
        technology_ids,
    )
    technologies_by_id = {
        technology.technology_id: technology for technology in technologies
    }
    if len(technologies_by_id) != len(technology_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more technology IDs do not exist",
        )

    employee_crud.replace_employee_skills(
        employee,
        [
            (
                technologies_by_id[skill.technology_id],
                skill.proficiency_level,
            )
            for skill in payload.skills
        ],
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The employee skills could not be updated",
        ) from error

    return [EmployeeSkillResponse.model_validate(skill) for skill in employee.skills]


@router.get("/employees", response_model=list[EmployeeResponse])
async def list_employees(
    _: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
    system_role: SystemRole | None = None,
    is_active: bool | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    technology_ids: list[int] | None = Query(default=None, max_length=24),
    min_proficiency: int | None = Query(default=None, ge=1, le=5),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EmployeeResponse]:
    if technology_ids and any(
        technology_id < 1 or technology_id > MAX_POSTGRES_INTEGER
        for technology_id in technology_ids
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Technology IDs must be between 1 and {MAX_POSTGRES_INTEGER}",
        )

    employees = await employee_crud.list_employees(
        session,
        system_role=system_role,
        is_active=is_active,
        search=search,
        technology_ids=technology_ids,
        min_proficiency=min_proficiency,
        limit=limit,
        offset=offset,
    )
    return [EmployeeResponse.model_validate(employee) for employee in employees]


@router.get(
    "/employees/competency-search",
    response_model=list[EmployeeCompetencySearchResponse],
)
async def search_employees_by_competencies(
    technology_ids: list[int] = Query(min_length=1, max_length=24),
    min_proficiency: int | None = Query(default=None, ge=1, le=5),
    min_available_allocation: int | None = Query(default=None, ge=0, le=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeCompetencySearchResponse]:
    if any(
        technology_id < 1 or technology_id > MAX_POSTGRES_INTEGER
        for technology_id in technology_ids
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Technology IDs must be between 1 and {MAX_POSTGRES_INTEGER}",
        )
    if len(technology_ids) != len(set(technology_ids)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Technology IDs must not contain duplicates",
        )

    technologies = await technology_crud.get_technologies_by_ids(
        session,
        set(technology_ids),
    )
    if len(technologies) != len(technology_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more technology IDs do not exist",
        )

    employees = await employee_crud.list_employees(
        session,
        system_role=None,
        system_roles=set(WORKER_ROLES),
        is_active=True,
        search=None,
        technology_ids=technology_ids,
        min_proficiency=min_proficiency,
        limit=limit if min_available_allocation is None else 1000,
        offset=offset if min_available_allocation is None else 0,
    )
    employee_ids = {employee.employee_id for employee in employees}
    allocations: dict[int, int] = {}
    if employee_ids:
        allocation_rows = await session.execute(
            select(
                ProjectMember.employee_id,
                func.coalesce(func.sum(ProjectMember.allocation_percentage), 0),
            )
            .join(Project, Project.project_id == ProjectMember.project_id)
            .where(
                ProjectMember.employee_id.in_(employee_ids),
                Project.status.in_(project_crud.ALLOCATION_COUNTED_PROJECT_STATUSES),
            )
            .group_by(ProjectMember.employee_id)
        )
        allocations = {
            emp_id: int(total or 0) for emp_id, total in allocation_rows
        }

    results: list[EmployeeCompetencySearchResponse] = []
    for employee in employees:
        current_alloc = allocations.get(employee.employee_id, 0)
        available_alloc = max(0, 100 - current_alloc)
        if (
            min_available_allocation is not None
            and available_alloc < min_available_allocation
        ):
            continue
        item = EmployeeCompetencySearchResponse.model_validate(employee)
        item.current_allocation_percentage = current_alloc
        item.available_allocation_percentage = available_alloc
        results.append(item)

    if min_available_allocation is not None:
        return results[offset : offset + limit]
    return results


@router.patch("/employees/{employee_id}", response_model=EmployeeResponse)
async def update_employee(
    payload: EmployeeUpdateRequest,
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> EmployeeResponse:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one employee field must be provided",
        )
    if any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Employee fields cannot be null",
        )

    active_admin_ids: list[int] | None = None
    if "system_role" in changes:
        active_admin_ids = await _lock_active_admins(session)

    employee = await session.scalar(
        select(Employee)
        .options(selectinload(Employee.skills).selectinload(EmployeeSkill.technology))
        .where(Employee.employee_id == employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    if (
        active_admin_ids is not None
        and employee.is_active
        and employee.system_role == "ADMIN"
        and changes["system_role"] != "ADMIN"
        and len(active_admin_ids) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last active administrator cannot be demoted",
        )

    for field, value in changes.items():
        setattr(employee, field, value)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists or the data violates a database constraint",
        ) from error

    return EmployeeResponse.model_validate(employee)


@router.put(
    "/employees/{employee_id}/skills",
    response_model=EmployeeResponse,
)
async def replace_employee_skills(
    payload: EmployeeSkillsUpdateRequest,
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> EmployeeResponse:
    await _replace_employee_skills(session, employee_id, payload)
    employee = await employee_crud.get_employee_by_id_with_skills(
        session,
        employee_id,
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )
    return EmployeeResponse.model_validate(employee)


@router.patch(
    "/employees/{employee_id}/status",
    response_model=EmployeeResponse,
)
async def update_employee_status(
    payload: EmployeeStatusUpdateRequest,
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    administrator: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> EmployeeResponse:
    active_admin_ids = await _lock_active_admins(session)
    employee = await session.scalar(
        select(Employee)
        .options(selectinload(Employee.skills).selectinload(EmployeeSkill.technology))
        .where(Employee.employee_id == employee_id)
        .with_for_update()
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    if not payload.is_active and employee.employee_id == administrator.employee_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An administrator cannot deactivate their own account",
        )
    if (
        not payload.is_active
        and employee.is_active
        and employee.system_role == "ADMIN"
        and len(active_admin_ids) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The last active administrator cannot be deactivated",
        )

    was_active = employee.is_active
    employee.is_active = payload.is_active
    if not payload.is_active:
        now = datetime.now(timezone.utc)
        if was_active:
            employee.auth_version += 1
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.employee_id == employee_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    await session.commit()
    return EmployeeResponse.model_validate(employee)
