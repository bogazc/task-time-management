from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.projects import ALLOCATION_COUNTED_PROJECT_STATUSES
from app.models.employees import Employee
from app.models.projects import Project, ProjectMember
from app.models.tasks import Task, TimeLog


async def get_project_task_report_rows(
    session: AsyncSession,
    project_id: int,
    *,
    period_start: date | None = None,
    period_end: date | None = None,
) -> list[tuple[int, str, Decimal, Decimal, Decimal]]:
    root_tasks_result = await session.execute(
        select(Task.task_id, Task.title, Task.estimated_hours)
        .where(
            Task.project_id == project_id,
            Task.parent_task_id.is_(None),
        )
        .order_by(Task.start_date, Task.deadline, Task.task_id)
    )
    root_tasks = list(root_tasks_result)

    root_task_id = func.coalesce(Task.parent_task_id, Task.task_id)
    actual_conditions = [Task.project_id == project_id]
    if period_start is not None:
        actual_conditions.append(TimeLog.work_date >= period_start)
    if period_end is not None:
        actual_conditions.append(TimeLog.work_date <= period_end)

    actual_rows_result = await session.execute(
        select(
            root_task_id,
            func.sum(TimeLog.hours_spent),
            func.sum(TimeLog.hours_spent * Employee.hourly_rate),
        )
        .join(Task, Task.task_id == TimeLog.task_id)
        .join(Employee, Employee.employee_id == TimeLog.employee_id)
        .where(*actual_conditions)
        .group_by(root_task_id)
    )
    actual_rows = {
        task_id: (Decimal(hours or 0), Decimal(cost or 0))
        for task_id, hours, cost in actual_rows_result
    }

    return [
        (
            task_id,
            title,
            Decimal(estimated_hours),
            *actual_rows.get(task_id, (Decimal("0.00"), Decimal("0.00"))),
        )
        for task_id, title, estimated_hours in root_tasks
    ]


async def list_employee_workload_components(
    session: AsyncSession,
    period_start: date,
    period_end: date,
    *,
    project_id: int | None = None,
) -> tuple[
    list[tuple[int, str, str]],
    dict[int, int],
    dict[int, tuple[Decimal, Decimal]],
]:
    employee_rows_result = await session.execute(
        select(Employee.employee_id, Employee.first_name, Employee.last_name)
        .order_by(Employee.last_name, Employee.first_name, Employee.employee_id)
    )
    employee_rows = list(employee_rows_result)

    allocation_statement = (
        select(
            ProjectMember.employee_id,
            func.sum(ProjectMember.allocation_percentage),
        )
        .join(Project, Project.project_id == ProjectMember.project_id)
        .join(Employee, Employee.employee_id == ProjectMember.employee_id)
        .where(
            Employee.is_active.is_(True),
            Project.status.in_(ALLOCATION_COUNTED_PROJECT_STATUSES),
        )
        .group_by(ProjectMember.employee_id)
    )
    if project_id is not None:
        allocation_statement = allocation_statement.where(
            Project.project_id == project_id
        )
    allocation_result = await session.execute(allocation_statement)
    allocations = {
        employee_id: int(allocation or 0)
        for employee_id, allocation in allocation_result
    }

    actual_statement = (
        select(
            TimeLog.employee_id,
            func.sum(TimeLog.hours_spent),
            func.sum(TimeLog.hours_spent * Employee.hourly_rate),
        )
        .join(Employee, Employee.employee_id == TimeLog.employee_id)
        .join(Task, Task.task_id == TimeLog.task_id)
        .where(
            TimeLog.work_date >= period_start,
            TimeLog.work_date <= period_end,
        )
        .group_by(TimeLog.employee_id)
    )
    if project_id is not None:
        actual_statement = actual_statement.where(Task.project_id == project_id)
    actual_result = await session.execute(actual_statement)
    actuals = {
        employee_id: (Decimal(hours or 0), Decimal(cost or 0))
        for employee_id, hours, cost in actual_result
    }
    return employee_rows, allocations, actuals
