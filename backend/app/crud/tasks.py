from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Employee, Technology
from app.models.projects import ProjectMember, ProjectTechRecommendation
from app.models.tasks import Task, TaskAssignment, TimeLog


async def list_project_tasks(
    session: AsyncSession,
    project_id: int,
    *,
    limit: int,
    offset: int,
) -> list[Task]:
    result = await session.scalars(
        select(Task)
        .where(Task.project_id == project_id)
        .order_by(Task.start_date, Task.deadline, Task.task_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_employee_assigned_tasks(
    session: AsyncSession,
    employee_id: int,
    *,
    limit: int,
    offset: int,
) -> list[Task]:
    result = await session.scalars(
        select(Task)
        .join(
            TaskAssignment,
            (TaskAssignment.task_id == Task.task_id)
            & (TaskAssignment.project_id == Task.project_id),
        )
        .where(TaskAssignment.employee_id == employee_id)
        .order_by(Task.start_date, Task.deadline, Task.task_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_available_tasks(
    session: AsyncSession,
    employee_id: int,
    *,
    required_technology_id: int | None = None,
    project_id: int | None = None,
    status_filter: str | None = None,
    limit: int,
    offset: int,
) -> list[Task]:
    active_membership = (
        select(ProjectMember.employee_id)
        .join(Employee, Employee.employee_id == ProjectMember.employee_id)
        .where(
            ProjectMember.project_id == Task.project_id,
            ProjectMember.employee_id == employee_id,
            Employee.is_active.is_(True),
        )
        .exists()
    )
    existing_assignment = (
        select(TaskAssignment.employee_id)
        .where(
            TaskAssignment.task_id == Task.task_id,
            TaskAssignment.project_id == Task.project_id,
        )
        .exists()
    )
    conditions = [active_membership, ~existing_assignment]
    if status_filter is not None:
        conditions.append(Task.status == status_filter)
    else:
        conditions.append(Task.status.in_(("BACKLOG", "TODO")))
    if required_technology_id is not None:
        conditions.append(Task.required_technology_id == required_technology_id)
    if project_id is not None:
        conditions.append(Task.project_id == project_id)

    result = await session.scalars(
        select(Task)
        .where(*conditions)
        .order_by(Task.start_date, Task.deadline, Task.task_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_task(session: AsyncSession, task_id: int) -> Task | None:
    return await session.get(Task, task_id)


async def get_task_for_update(
    session: AsyncSession,
    task_id: int,
) -> Task | None:
    return await session.scalar(
        select(Task)
        .where(Task.task_id == task_id)
        .with_for_update()
    )


async def list_task_employee_ids(
    session: AsyncSession,
    task_ids: set[int],
) -> dict[int, list[int]]:
    if not task_ids:
        return {}

    result = await session.execute(
        select(TaskAssignment.task_id, TaskAssignment.employee_id)
        .where(TaskAssignment.task_id.in_(task_ids))
        .order_by(TaskAssignment.task_id, TaskAssignment.employee_id)
    )
    employee_ids_by_task: dict[int, list[int]] = {}
    for task_id, employee_id in result:
        employee_ids_by_task.setdefault(task_id, []).append(employee_id)
    return employee_ids_by_task


async def get_active_project_member_ids(
    session: AsyncSession,
    project_id: int,
    employee_ids: set[int],
) -> set[int]:
    if not employee_ids:
        return set()

    result = await session.scalars(
        select(ProjectMember.employee_id)
        .join(Employee, Employee.employee_id == ProjectMember.employee_id)
        .where(
            ProjectMember.project_id == project_id,
            ProjectMember.employee_id.in_(employee_ids),
            Employee.is_active.is_(True),
        )
    )
    return set(result)


def create_task(
    session: AsyncSession,
    *,
    project_id: int,
    parent_task_id: int | None = None,
    required_technology: Technology | None,
    title: str,
    description: str | None,
    acceptance_criteria: str | None,
    status: str,
    start_date: date,
    deadline: date,
    estimated_hours: Decimal,
) -> Task:
    task = Task(
        project_id=project_id,
        parent_task_id=parent_task_id,
        required_technology=required_technology,
        title=title,
        description=description,
        acceptance_criteria=acceptance_criteria,
        status=status,
        start_date=start_date,
        deadline=deadline,
        estimated_hours=estimated_hours,
    )
    session.add(task)
    return task


def replace_task_employee_assignments(
    session: AsyncSession,
    task: Task,
    employee_ids: list[int],
) -> None:
    session.add_all(
        TaskAssignment(
            task_id=task.task_id,
            project_id=task.project_id,
            employee_id=employee_id,
        )
        for employee_id in employee_ids
    )


async def remove_task_employee_assignments(
    session: AsyncSession,
    task: Task,
) -> None:
    await session.execute(
        delete(TaskAssignment).where(TaskAssignment.task_id == task.task_id)
    )


def update_task(task: Task, changes: dict[str, object]) -> None:
    for field, value in changes.items():
        setattr(task, field, value)


async def list_project_tech_notes_for_tasks(
    session: AsyncSession,
    tasks: list[Task],
) -> dict[tuple[int, int], tuple[str | None, str | None]]:
    pairs = {
        (task.project_id, task.required_technology_id)
        for task in tasks
        if task.required_technology_id is not None
    }
    if not pairs:
        return {}

    project_ids = {project_id for project_id, _ in pairs}
    technology_ids = {technology_id for _, technology_id in pairs}
    result = await session.execute(
        select(
            ProjectTechRecommendation.project_id,
            ProjectTechRecommendation.technology_id,
            ProjectTechRecommendation.architect_notes,
            ProjectTechRecommendation.reference_url,
        ).where(
            ProjectTechRecommendation.project_id.in_(project_ids),
            ProjectTechRecommendation.technology_id.in_(technology_ids),
        )
    )
    return {
        (project_id, technology_id): (architect_notes, reference_url)
        for project_id, technology_id, architect_notes, reference_url in result
        if (project_id, technology_id) in pairs
    }


async def task_has_time_logs(
    session: AsyncSession,
    task_id: int,
) -> bool:
    return bool(
        await session.scalar(
            select(TimeLog.time_log_id)
            .where(TimeLog.task_id == task_id)
            .limit(1)
        )
    )


async def employee_has_unfinished_tasks(
    session: AsyncSession,
    project_id: int,
    employee_id: int,
) -> bool:
    return bool(
        await session.scalar(
            select(Task.task_id)
            .join(
                TaskAssignment,
                (TaskAssignment.task_id == Task.task_id)
                & (TaskAssignment.project_id == Task.project_id),
            )
            .where(
                Task.project_id == project_id,
                TaskAssignment.employee_id == employee_id,
                Task.status != "DONE",
            )
            .limit(1)
        )
    )
