from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Employee
from app.models.meetings import MeetingParticipant, ScheduledMeeting
from app.models.tasks import Task, TaskAssignment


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


async def list_employee_task_schedule_entries(
    session: AsyncSession,
    employee_id: int,
    start_date: date,
    end_date: date,
) -> list[Task]:
    result = await session.scalars(
        select(Task)
        .join(
            TaskAssignment,
            (TaskAssignment.task_id == Task.task_id)
            & (TaskAssignment.project_id == Task.project_id),
        )
        .where(
            TaskAssignment.employee_id == employee_id,
            Task.start_date <= end_date,
            Task.deadline >= start_date,
        )
        .order_by(
            Task.start_date,
            Task.deadline,
            Task.task_id,
        )
    )
    return list(result)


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


async def list_employee_schedule_intervals(
    session: AsyncSession,
    employee_ids: set[int],
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_meeting_id: int | None = None,
) -> dict[int, list[tuple[datetime, datetime]]]:
    if not employee_ids:
        return {}

    intervals_by_employee = {employee_id: [] for employee_id in employee_ids}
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
