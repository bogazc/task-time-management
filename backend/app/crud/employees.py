from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Employee


async def list_employees(
    session: AsyncSession,
    *,
    system_role: str | None,
    is_active: bool | None,
    search: str | None,
    limit: int,
    offset: int,
) -> list[Employee]:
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

    result = await session.scalars(
        select(Employee)
        .where(*conditions)
        .order_by(Employee.last_name, Employee.first_name, Employee.employee_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_employee_by_id(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.get(Employee, employee_id)


async def get_employee_by_id_for_update(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.scalar(
        select(Employee)
        .where(Employee.employee_id == employee_id)
        .with_for_update()
    )


async def get_employee_by_email(
    session: AsyncSession,
    email: str,
) -> Employee | None:
    return await session.scalar(
        select(Employee).where(Employee.email == email)
    )


async def get_active_admin_ids_for_update(session: AsyncSession) -> list[int]:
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


def create_employee(
    session: AsyncSession,
    *,
    first_name: str,
    last_name: str,
    email: str,
    password_hash: str,
    system_role: str,
    hourly_rate: Decimal,
) -> Employee:
    employee = Employee(
        first_name=first_name,
        last_name=last_name,
        email=email,
        password_hash=password_hash,
        system_role=system_role,
        hourly_rate=hourly_rate,
    )
    session.add(employee)
    return employee


def update_employee_fields(employee: Employee, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(employee, field, value)


def update_employee_status(employee: Employee, is_active: bool) -> None:
    was_active = employee.is_active
    employee.is_active = is_active
    if was_active and not is_active:
        employee.auth_version += 1


def update_employee_password_hash(employee: Employee, password_hash: str) -> None:
    employee.password_hash = password_hash
