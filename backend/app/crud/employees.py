from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crud.utils import escape_like
from app.models.employees import Employee, EmployeeSkill, Technology


async def list_employees(
    session: AsyncSession,
    *,
    system_role: str | None,
    system_roles: set[str] | None = None,
    is_active: bool | None,
    search: str | None,
    technology_ids: list[int] | None,
    min_proficiency: int | None,
    limit: int,
    offset: int,
) -> list[Employee]:
    conditions = []
    if system_role is not None:
        conditions.append(Employee.system_role == system_role)
    if system_roles is not None:
        conditions.append(Employee.system_role.in_(system_roles))
    if is_active is not None:
        conditions.append(Employee.is_active.is_(is_active))
    if search is not None and search.strip():
        search_pattern = f"%{escape_like(search.strip())}%"
        conditions.append(
            or_(
                Employee.first_name.ilike(search_pattern, escape="\\"),
                Employee.last_name.ilike(search_pattern, escape="\\"),
                Employee.email.ilike(search_pattern, escape="\\"),
            )
        )

    selected_technology_ids = set(technology_ids or [])
    if selected_technology_ids or min_proficiency is not None:
        skill_conditions = []
        if selected_technology_ids:
            skill_conditions.append(
                EmployeeSkill.technology_id.in_(selected_technology_ids)
            )
        if min_proficiency is not None:
            skill_conditions.append(
                EmployeeSkill.proficiency_level >= min_proficiency
            )

        matching_employees = (
            select(EmployeeSkill.employee_id)
            .where(*skill_conditions)
            .group_by(EmployeeSkill.employee_id)
        )
        if selected_technology_ids:
            matching_employees = matching_employees.having(
                func.count(func.distinct(EmployeeSkill.technology_id))
                == len(selected_technology_ids)
            )
        conditions.append(Employee.employee_id.in_(matching_employees))

    result = await session.scalars(
        select(Employee)
        .options(
            selectinload(Employee.skills).selectinload(EmployeeSkill.technology)
        )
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


async def get_employee_by_id_with_skills(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.scalar(
        select(Employee)
        .options(
            selectinload(Employee.skills).selectinload(EmployeeSkill.technology)
        )
        .where(Employee.employee_id == employee_id)
    )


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


def assign_employee_skills(
    employee: Employee,
    skills: list[tuple[Technology, int]],
) -> None:
    employee.skills.extend(
        EmployeeSkill(
            technology=technology,
            proficiency_level=proficiency_level,
        )
        for technology, proficiency_level in skills
    )


def replace_employee_skills(
    employee: Employee,
    skills: list[tuple[Technology, int]],
) -> None:
    desired_skills = {
        technology.technology_id: (technology, proficiency_level)
        for technology, proficiency_level in skills
    }

    for existing_skill in list(employee.skills):
        desired = desired_skills.pop(existing_skill.technology_id, None)
        if desired is None:
            employee.skills.remove(existing_skill)
        else:
            existing_skill.proficiency_level = desired[1]

    employee.skills.extend(
        EmployeeSkill(
            technology=technology,
            proficiency_level=proficiency_level,
        )
        for technology, proficiency_level in desired_skills.values()
    )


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
