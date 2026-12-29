from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.utils import escape_like
from app.models.employees import Employee, Technology
from app.models.projects import Project, ProjectMember, ProjectTechRecommendation


ALLOCATION_COUNTED_PROJECT_STATUSES = frozenset(
    {"PLANNING", "IN_PROGRESS", "ON_HOLD"}
)


async def list_projects(
    session: AsyncSession,
    *,
    client_id: int | None,
    manager_id: int | None,
    status_filter: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> list[Project]:
    conditions = []
    if client_id is not None:
        conditions.append(Project.client_id == client_id)
    if manager_id is not None:
        conditions.append(Project.manager_id == manager_id)
    if status_filter is not None:
        conditions.append(Project.status == status_filter)
    if search is not None and search.strip():
        search_pattern = f"%{escape_like(search.strip())}%"
        conditions.append(
            or_(
                Project.name.ilike(search_pattern, escape="\\"),
                Project.description.ilike(search_pattern, escape="\\"),
            )
        )

    result = await session.scalars(
        select(Project)
        .where(*conditions)
        .order_by(Project.deadline, Project.project_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_employee_projects(
    session: AsyncSession,
    employee_id: int,
    *,
    status_filter: str | None = None,
    limit: int,
    offset: int,
) -> list[Project]:
    conditions = [ProjectMember.employee_id == employee_id]
    if status_filter is not None:
        conditions.append(Project.status == status_filter)

    result = await session.scalars(
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.project_id)
        .where(*conditions)
        .order_by(Project.deadline, Project.project_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_project(session: AsyncSession, project_id: int) -> Project | None:
    return await session.get(Project, project_id)


async def get_project_for_update(
    session: AsyncSession,
    project_id: int,
) -> Project | None:
    return await session.scalar(
        select(Project)
        .where(Project.project_id == project_id)
        .with_for_update()
    )


async def get_active_project_manager(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.scalar(
        select(Employee).where(
            Employee.employee_id == employee_id,
            Employee.is_active.is_(True),
            Employee.system_role.in_(("ADMIN", "PM")),
        )
    )


async def get_active_employee_for_update(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.scalar(
        select(Employee).where(
            Employee.employee_id == employee_id,
            Employee.is_active.is_(True),
        ).with_for_update()
    )


async def get_employee_for_update(
    session: AsyncSession,
    employee_id: int,
) -> Employee | None:
    return await session.scalar(
        select(Employee)
        .where(Employee.employee_id == employee_id)
        .with_for_update()
    )


async def lock_employees_for_update(
    session: AsyncSession,
    employee_ids: set[int],
) -> list[Employee]:
    if not employee_ids:
        return []

    result = await session.scalars(
        select(Employee)
        .where(Employee.employee_id.in_(employee_ids))
        .order_by(Employee.employee_id)
        .with_for_update()
    )
    return list(result)


async def list_project_member_allocations(
    session: AsyncSession,
    project_id: int,
) -> list[tuple[int, int]]:
    result = await session.execute(
        select(ProjectMember.employee_id, ProjectMember.allocation_percentage)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.employee_id)
    )
    return [(employee_id, allocation) for employee_id, allocation in result]


async def get_employee_allocation_total(
    session: AsyncSession,
    employee_id: int,
    *,
    excluding_project_id: int | None = None,
) -> int:
    statement = (
        select(func.coalesce(func.sum(ProjectMember.allocation_percentage), 0))
        .join(Project, Project.project_id == ProjectMember.project_id)
        .where(
            ProjectMember.employee_id == employee_id,
            Project.status.in_(ALLOCATION_COUNTED_PROJECT_STATUSES),
        )
    )
    if excluding_project_id is not None:
        statement = statement.where(Project.project_id != excluding_project_id)

    total = await session.scalar(statement)
    return int(total or 0)


def create_project(
    session: AsyncSession,
    *,
    client_id: int,
    manager_id: int,
    name: str,
    description: str | None,
    complexity_level: str,
    estimated_hours: Decimal | None,
    start_date: date,
    deadline: date,
    status: str,
) -> Project:
    project = Project(
        client_id=client_id,
        manager_id=manager_id,
        name=name,
        description=description,
        complexity_level=complexity_level,
        estimated_hours=estimated_hours,
        start_date=start_date,
        deadline=deadline,
        status=status,
    )
    session.add(project)
    return project


def update_project(project: Project, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(project, field, value)


async def list_project_members(
    session: AsyncSession,
    project_id: int,
) -> list[tuple[ProjectMember, Employee]]:
    result = await session.execute(
        select(ProjectMember, Employee)
        .join(Employee, Employee.employee_id == ProjectMember.employee_id)
        .where(ProjectMember.project_id == project_id)
        .order_by(Employee.last_name, Employee.first_name, Employee.employee_id)
    )
    return [(member, employee) for member, employee in result]


async def get_project_member(
    session: AsyncSession,
    project_id: int,
    employee_id: int,
) -> ProjectMember | None:
    return await session.get(ProjectMember, (project_id, employee_id))


def add_project_member(
    session: AsyncSession,
    *,
    project_id: int,
    employee_id: int,
    project_role: str,
    allocation_percentage: int,
) -> ProjectMember:
    member = ProjectMember(
        project_id=project_id,
        employee_id=employee_id,
        project_role=project_role,
        allocation_percentage=allocation_percentage,
    )
    session.add(member)
    return member


def update_project_member(
    member: ProjectMember,
    changes: dict[str, object],
) -> None:
    for field, value in changes.items():
        setattr(member, field, value)


async def list_project_technologies(
    session: AsyncSession,
    project_id: int,
) -> list[tuple[ProjectTechRecommendation, Technology]]:
    result = await session.execute(
        select(ProjectTechRecommendation, Technology)
        .join(
            Technology,
            Technology.technology_id
            == ProjectTechRecommendation.technology_id,
        )
        .where(ProjectTechRecommendation.project_id == project_id)
        .order_by(Technology.category, Technology.name)
    )
    return [(recommendation, technology) for recommendation, technology in result]


async def get_project_technology(
    session: AsyncSession,
    project_id: int,
    technology_id: int,
) -> ProjectTechRecommendation | None:
    return await session.get(
        ProjectTechRecommendation,
        (project_id, technology_id),
    )


def add_project_technology(
    session: AsyncSession,
    *,
    project_id: int,
    technology_id: int,
    architect_notes: str | None,
    reference_url: str | None = None,
) -> ProjectTechRecommendation:
    recommendation = ProjectTechRecommendation(
        project_id=project_id,
        technology_id=technology_id,
        architect_notes=architect_notes,
        reference_url=reference_url,
    )
    session.add(recommendation)
    return recommendation

