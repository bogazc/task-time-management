from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employees import Employee
from app.models.meetings import MeetingParticipant, ScheduledMeeting


async def list_scheduled_meetings(
    session: AsyncSession,
    *,
    starts_at_from: datetime | None,
    starts_at_before: datetime | None,
    limit: int,
    offset: int,
) -> list[ScheduledMeeting]:
    statement = select(ScheduledMeeting)
    if starts_at_from is not None:
        statement = statement.where(ScheduledMeeting.ends_at > starts_at_from)
    if starts_at_before is not None:
        statement = statement.where(ScheduledMeeting.starts_at < starts_at_before)

    result = await session.scalars(
        statement
        .order_by(ScheduledMeeting.starts_at, ScheduledMeeting.meeting_id)
        .limit(limit)
        .offset(offset)
    )
    return list(result)


async def get_scheduled_meeting(
    session: AsyncSession,
    meeting_id: int,
    *,
    for_update: bool = False,
) -> ScheduledMeeting | None:
    statement = select(ScheduledMeeting).where(
        ScheduledMeeting.meeting_id == meeting_id
    )
    if for_update:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def list_meeting_participant_ids(
    session: AsyncSession,
    meeting_ids: set[int],
) -> dict[int, list[int]]:
    if not meeting_ids:
        return {}

    result = await session.execute(
        select(MeetingParticipant.meeting_id, MeetingParticipant.employee_id)
        .where(MeetingParticipant.meeting_id.in_(meeting_ids))
        .order_by(MeetingParticipant.meeting_id, MeetingParticipant.employee_id)
    )
    employee_ids_by_meeting: dict[int, list[int]] = {}
    for meeting_id, employee_id in result:
        employee_ids_by_meeting.setdefault(meeting_id, []).append(employee_id)
    return employee_ids_by_meeting


async def get_active_employee_ids(
    session: AsyncSession,
    employee_ids: set[int],
) -> set[int]:
    if not employee_ids:
        return set()

    result = await session.scalars(
        select(Employee.employee_id).where(
            Employee.employee_id.in_(employee_ids),
            Employee.is_active.is_(True),
        )
    )
    return set(result)


def create_scheduled_meeting(
    session: AsyncSession,
    *,
    title: str,
    starts_at: datetime,
    ends_at: datetime,
) -> ScheduledMeeting:
    meeting = ScheduledMeeting(
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    session.add(meeting)
    return meeting


async def replace_meeting_participants(
    session: AsyncSession,
    meeting_id: int,
    employee_ids: list[int],
) -> None:
    await session.execute(
        delete(MeetingParticipant).where(
            MeetingParticipant.meeting_id == meeting_id
        )
    )
    session.add_all(
        MeetingParticipant(meeting_id=meeting_id, employee_id=employee_id)
        for employee_id in employee_ids
    )


def update_scheduled_meeting(
    meeting: ScheduledMeeting,
    *,
    title: str,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    meeting.title = title
    meeting.starts_at = starts_at
    meeting.ends_at = ends_at
