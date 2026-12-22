from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tasks import Task


async def list_task_subtasks(
    session: AsyncSession,
    parent_task_id: int,
    *,
    limit: int,
    offset: int,
) -> list[Task]:
    result = await session.scalars(
        select(Task)
        .where(Task.parent_task_id == parent_task_id)
        .order_by(Task.start_date, Task.deadline, Task.task_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def count_task_subtasks(
    session: AsyncSession,
    parent_task_id: int,
) -> int:
    count = await session.scalar(
        select(func.count(Task.task_id)).where(
            Task.parent_task_id == parent_task_id
        )
    )
    return int(count or 0)


async def task_has_child_tasks(
    session: AsyncSession,
    task_id: int,
) -> bool:
    return bool(
        await session.scalar(
            select(Task.task_id)
            .where(Task.parent_task_id == task_id)
            .limit(1)
        )
    )


async def task_has_subtask_outside_date_range(
    session: AsyncSession,
    parent_task_id: int,
    start_date: date,
    deadline: date,
) -> bool:
    return (
        await session.scalar(
            select(Task.task_id)
            .where(
                Task.parent_task_id == parent_task_id,
                or_(
                    Task.start_date < start_date,
                    Task.deadline > deadline,
                ),
            )
            .limit(1)
        )
        is not None
    )


async def get_task_subtask_estimated_hours(
    session: AsyncSession,
    parent_task_id: int,
) -> Decimal:
    total = await session.scalar(
        select(func.coalesce(func.sum(Task.estimated_hours), Decimal("0.00"))).where(
            Task.parent_task_id == parent_task_id
        )
    )
    return Decimal(total or 0)


async def task_has_incomplete_subtasks(
    session: AsyncSession,
    parent_task_id: int,
) -> bool:
    return (
        await session.scalar(
            select(Task.task_id)
            .where(
                Task.parent_task_id == parent_task_id,
                Task.status != "DONE",
            )
            .limit(1)
        )
        is not None
    )
