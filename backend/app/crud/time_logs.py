from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tasks import TaskAssignment, TimeLog


async def list_employee_time_logs(
    session: AsyncSession,
    employee_id: int,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    task_id: int | None = None,
    limit: int,
    offset: int,
) -> list[TimeLog]:
    conditions = [TimeLog.employee_id == employee_id]
    if date_from is not None:
        conditions.append(TimeLog.work_date >= date_from)
    if date_to is not None:
        conditions.append(TimeLog.work_date <= date_to)
    if task_id is not None:
        conditions.append(TimeLog.task_id == task_id)

    result = await session.scalars(
        select(TimeLog)
        .where(*conditions)
        .order_by(TimeLog.work_date.desc(), TimeLog.time_log_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def list_task_time_logs(
    session: AsyncSession,
    task_id: int,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    employee_id: int | None = None,
    limit: int,
    offset: int,
) -> list[TimeLog]:
    conditions = [TimeLog.task_id == task_id]
    if date_from is not None:
        conditions.append(TimeLog.work_date >= date_from)
    if date_to is not None:
        conditions.append(TimeLog.work_date <= date_to)
    if employee_id is not None:
        conditions.append(TimeLog.employee_id == employee_id)

    result = await session.scalars(
        select(TimeLog)
        .where(*conditions)
        .order_by(TimeLog.work_date.desc(), TimeLog.time_log_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_time_log_for_update(
    session: AsyncSession,
    time_log_id: int,
) -> TimeLog | None:
    return await session.scalar(
        select(TimeLog)
        .where(TimeLog.time_log_id == time_log_id)
        .with_for_update()
    )


async def employee_is_assigned_to_task(
    session: AsyncSession,
    task_id: int,
    employee_id: int,
) -> bool:
    return (
        await session.scalar(
            select(TaskAssignment.task_id)
            .where(
                TaskAssignment.task_id == task_id,
                TaskAssignment.employee_id == employee_id,
            )
            .limit(1)
        )
        is not None
    )


def create_time_log(
    session: AsyncSession,
    *,
    task_id: int,
    employee_id: int,
    work_date: date,
    hours_spent: Decimal,
    work_description: str,
) -> TimeLog:
    time_log = TimeLog(
        task_id=task_id,
        employee_id=employee_id,
        work_date=work_date,
        hours_spent=hours_spent,
        work_description=work_description,
    )
    session.add(time_log)
    return time_log


def update_time_log(
    time_log: TimeLog,
    changes: dict[str, object],
) -> None:
    for field, value in changes.items():
        setattr(time_log, field, value)
