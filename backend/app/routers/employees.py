from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.auth_tokens import RefreshToken
from app.models.employees import Employee
from app.routers.auth import require_admin
from app.schemas.auth import (
    EmployeeResponse,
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


@router.get("/employees", response_model=list[EmployeeResponse])
async def list_employees(
    _: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
    system_role: SystemRole | None = None,
    is_active: bool | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[EmployeeResponse]:
    conditions = []
    if system_role is not None:
        conditions.append(Employee.system_role == system_role)
    if is_active is not None:
        conditions.append(Employee.is_active.is_(is_active))
    if search is not None and search.strip():
        search_pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Employee.first_name.ilike(search_pattern),
                Employee.last_name.ilike(search_pattern),
                Employee.email.ilike(search_pattern),
            )
        )

    employees = await session.scalars(
        select(Employee)
        .where(*conditions)
        .order_by(Employee.last_name, Employee.first_name, Employee.employee_id)
        .limit(limit)
        .offset(offset)
    )
    return [EmployeeResponse.model_validate(employee) for employee in employees]


@router.patch("/employees/{employee_id}", response_model=EmployeeResponse)
async def update_employee(
    employee_id: int,
    payload: EmployeeUpdateRequest,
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


@router.patch(
    "/employees/{employee_id}/status",
    response_model=EmployeeResponse,
)
async def update_employee_status(
    employee_id: int,
    payload: EmployeeStatusUpdateRequest,
    administrator: Employee = Depends(require_admin),
    session: AsyncSession = Depends(get_db),
) -> EmployeeResponse:
    active_admin_ids = await _lock_active_admins(session)
    employee = await session.scalar(
        select(Employee)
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
