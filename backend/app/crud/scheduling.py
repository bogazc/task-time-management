from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Employee
from app.models.meetings import MeetingParticipant, ScheduledMeeting
from app.models.tasks import Task, TaskAssignment, TaskScheduleBlock


async def lock_employees_for_schedule(
    session: AsyncSession,
    employee_ids: set[int],
) -> None:
    if not employee_ids:
        return
    result = await session.scalars(
        select(Employee.employee_id)
        .where(Employee.employee_id.in_(employee_ids))
        .order_by(Employee.employee_id)
        .with_for_update()
    )
    list(result)


async def get_task_for_scheduling(
    session: AsyncSession,
    task_id: int,
    *,
    for_update: bool = False,
) -> Task | None:
    statement = select(Task).where(Task.task_id == task_id)
    if for_update:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def employee_exists_for_scheduling(
    session: AsyncSession,
    employee_id: int,
) -> bool:
    return (
        await session.scalar(
            select(Employee.employee_id).where(
                Employee.employee_id == employee_id
            )
        )
        is not None
    )


async def get_active_task_assignment(
    session: AsyncSession,
    task_id: int,
    employee_id: int,
) -> TaskAssignment | None:
    return await session.scalar(
        select(TaskAssignment)
        .join(
            Employee,
            Employee.employee_id == TaskAssignment.employee_id,
        )
        .where(
            TaskAssignment.task_id == task_id,
            TaskAssignment.employee_id == employee_id,
            Employee.is_active.is_(True),
        )
    )


async def list_task_schedule_blocks(
    session: AsyncSession,
    task_id: int,
) -> list[TaskScheduleBlock]:
    result = await session.scalars(
        select(TaskScheduleBlock)
        .where(TaskScheduleBlock.task_id == task_id)
        .order_by(TaskScheduleBlock.starts_at, TaskScheduleBlock.schedule_block_id)
    )
    return list(result)


async def list_employee_task_schedule_entries(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> list[tuple[TaskScheduleBlock, str]]:
    result = await session.execute(
        select(TaskScheduleBlock, Task.title)
        .join(Task, Task.task_id == TaskScheduleBlock.task_id)
        .where(
            TaskScheduleBlock.employee_id == employee_id,
            TaskScheduleBlock.starts_at < ends_at,
            TaskScheduleBlock.ends_at > starts_at,
        )
        .order_by(
            TaskScheduleBlock.starts_at,
            TaskScheduleBlock.schedule_block_id,
        )
    )
    return [(block, title) for block, title in result]


async def list_employee_meeting_schedule_entries(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> list[ScheduledMeeting]:
    result = await session.scalars(
        select(ScheduledMeeting)
        .join(
            MeetingParticipant,
            MeetingParticipant.meeting_id == ScheduledMeeting.meeting_id,
        )
        .where(
            MeetingParticipant.employee_id == employee_id,
            ScheduledMeeting.starts_at < ends_at,
            ScheduledMeeting.ends_at > starts_at,
        )
        .order_by(ScheduledMeeting.starts_at, ScheduledMeeting.meeting_id)
    )
    return list(result)


async def has_overlapping_task_schedule_block(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_schedule_block_id: int | None = None,
) -> bool:
    statement = select(TaskScheduleBlock.schedule_block_id).where(
        TaskScheduleBlock.employee_id == employee_id,
        TaskScheduleBlock.starts_at < ends_at,
        TaskScheduleBlock.ends_at > starts_at,
    )
    if exclude_schedule_block_id is not None:
        statement = statement.where(
            TaskScheduleBlock.schedule_block_id != exclude_schedule_block_id
        )
    return await session.scalar(statement.limit(1)) is not None


async def has_overlapping_scheduled_meeting(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    return await has_overlapping_scheduled_meetings(
        session,
        {employee_id},
        starts_at,
        ends_at,
    )


async def has_overlapping_scheduled_meetings(
    session: AsyncSession,
    employee_ids: set[int],
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_meeting_id: int | None = None,
) -> bool:
    if not employee_ids:
        return False
    statement = (
        select(ScheduledMeeting.meeting_id)
        .join(
            MeetingParticipant,
            MeetingParticipant.meeting_id == ScheduledMeeting.meeting_id,
        )
        .where(
            MeetingParticipant.employee_id.in_(employee_ids),
            ScheduledMeeting.starts_at < ends_at,
            ScheduledMeeting.ends_at > starts_at,
        )
    )
    if exclude_meeting_id is not None:
        statement = statement.where(
            ScheduledMeeting.meeting_id != exclude_meeting_id
        )
    return await session.scalar(statement.limit(1)) is not None


async def has_overlapping_task_schedule_blocks(
    session: AsyncSession,
    employee_ids: set[int],
    starts_at: datetime,
    ends_at: datetime,
) -> bool:
    if not employee_ids:
        return False
    return (
        await session.scalar(
            select(TaskScheduleBlock.schedule_block_id)
            .where(
                TaskScheduleBlock.employee_id.in_(employee_ids),
                TaskScheduleBlock.starts_at < ends_at,
                TaskScheduleBlock.ends_at > starts_at,
            )
            .limit(1)
        )
        is not None
    )


async def list_employee_schedule_intervals(
    session: AsyncSession,
    employee_ids: set[int],
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_schedule_block_id: int | None = None,
    exclude_meeting_id: int | None = None,
) -> dict[int, list[tuple[datetime, datetime]]]:
    if not employee_ids:
        return {}

    intervals_by_employee = {employee_id: [] for employee_id in employee_ids}
    task_statement = select(
        TaskScheduleBlock.employee_id,
        TaskScheduleBlock.starts_at,
        TaskScheduleBlock.ends_at,
    ).where(
        TaskScheduleBlock.employee_id.in_(employee_ids),
        TaskScheduleBlock.starts_at < ends_at,
        TaskScheduleBlock.ends_at > starts_at,
    )
    if exclude_schedule_block_id is not None:
        task_statement = task_statement.where(
            TaskScheduleBlock.schedule_block_id != exclude_schedule_block_id
        )
    task_intervals = await session.execute(task_statement)
    for employee_id, interval_start, interval_end in task_intervals:
        intervals_by_employee[employee_id].append((interval_start, interval_end))

    meeting_statement = (
        select(
            MeetingParticipant.employee_id,
            ScheduledMeeting.starts_at,
            ScheduledMeeting.ends_at,
        )
        .join(
            ScheduledMeeting,
            ScheduledMeeting.meeting_id == MeetingParticipant.meeting_id,
        )
        .where(
            MeetingParticipant.employee_id.in_(employee_ids),
            ScheduledMeeting.starts_at < ends_at,
            ScheduledMeeting.ends_at > starts_at,
        )
    )
    if exclude_meeting_id is not None:
        meeting_statement = meeting_statement.where(
            ScheduledMeeting.meeting_id != exclude_meeting_id
        )
    meeting_intervals = await session.execute(meeting_statement)
    for employee_id, interval_start, interval_end in meeting_intervals:
        intervals_by_employee[employee_id].append((interval_start, interval_end))

    return intervals_by_employee


async def get_task_schedule_block_for_update(
    session: AsyncSession,
    schedule_block_id: int,
) -> TaskScheduleBlock | None:
    return await session.scalar(
        select(TaskScheduleBlock)
        .where(TaskScheduleBlock.schedule_block_id == schedule_block_id)
        .with_for_update()
    )


def create_task_schedule_block(
    session: AsyncSession,
    *,
    task_id: int,
    project_id: int,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> TaskScheduleBlock:
    block = TaskScheduleBlock(
        task_id=task_id,
        project_id=project_id,
        employee_id=employee_id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    session.add(block)
    return block


def update_task_schedule_block(
    block: TaskScheduleBlock,
    *,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    block.starts_at = starts_at
    block.ends_at = ends_at


async def has_schedule_blocks_for_task_employees(
    session: AsyncSession,
    task_id: int,
    employee_ids: set[int],
) -> bool:
    if not employee_ids:
        return False
    return (
        await session.scalar(
            select(TaskScheduleBlock.schedule_block_id)
            .where(
                TaskScheduleBlock.task_id == task_id,
                TaskScheduleBlock.employee_id.in_(employee_ids),
            )
            .limit(1)
        )
        is not None
    )


async def employee_has_task_schedule_blocks(
    session: AsyncSession,
    project_id: int,
    employee_id: int,
) -> bool:
    return (
        await session.scalar(
            select(TaskScheduleBlock.schedule_block_id)
            .where(
                TaskScheduleBlock.project_id == project_id,
                TaskScheduleBlock.employee_id == employee_id,
            )
            .limit(1)
        )
        is not None
    )
