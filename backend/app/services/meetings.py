from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import meetings as meeting_crud
from app.crud import scheduling as scheduling_crud
from app.models.meetings import ScheduledMeeting
from app.schemas.meetings import (
    ScheduledMeetingCreateRequest,
    ScheduledMeetingUpdateRequest,
)
from app.services.scheduling import (
    MAX_DAILY_SCHEDULE_HOURS,
    employees_exceed_daily_schedule_limit,
)


class MeetingServiceError(Exception):
    pass


class MeetingNotFoundError(MeetingServiceError):
    pass


class MeetingValidationError(MeetingServiceError):
    pass


class MeetingConflictError(MeetingServiceError):
    pass


async def _lock_and_validate_participants(
    session: AsyncSession,
    employee_ids: set[int],
) -> None:
    await scheduling_crud.lock_employees_for_schedule(session, employee_ids)
    active_employee_ids = await meeting_crud.get_active_employee_ids(
        session,
        employee_ids,
    )
    if active_employee_ids != employee_ids:
        raise MeetingValidationError(
            "All meeting participants must be active employees"
        )


async def _get_meeting(
    session: AsyncSession,
    meeting_id: int,
    *,
    for_update: bool = False,
) -> ScheduledMeeting:
    meeting = await meeting_crud.get_scheduled_meeting(
        session,
        meeting_id,
        for_update=for_update,
    )
    if meeting is None:
        raise MeetingNotFoundError("Meeting not found")
    return meeting


async def list_scheduled_meetings(
    session: AsyncSession,
    *,
    starts_at_from: datetime | None,
    starts_at_before: datetime | None,
    limit: int,
    offset: int,
) -> list[tuple[ScheduledMeeting, list[int]]]:
    if (
        starts_at_from is not None
        and starts_at_before is not None
        and starts_at_from >= starts_at_before
    ):
        raise MeetingValidationError(
            "Meeting filter start must be before its end"
        )

    meetings = await meeting_crud.list_scheduled_meetings(
        session,
        starts_at_from=(
            starts_at_from.astimezone(timezone.utc)
            if starts_at_from is not None
            else None
        ),
        starts_at_before=(
            starts_at_before.astimezone(timezone.utc)
            if starts_at_before is not None
            else None
        ),
        limit=limit,
        offset=offset,
    )
    employee_ids_by_meeting = await meeting_crud.list_meeting_participant_ids(
        session,
        {meeting.meeting_id for meeting in meetings},
    )
    return [
        (meeting, employee_ids_by_meeting.get(meeting.meeting_id, []))
        for meeting in meetings
    ]


async def get_scheduled_meeting(
    session: AsyncSession,
    meeting_id: int,
) -> tuple[ScheduledMeeting, list[int]]:
    meeting = await _get_meeting(session, meeting_id)
    employee_ids_by_meeting = await meeting_crud.list_meeting_participant_ids(
        session,
        {meeting_id},
    )
    return meeting, employee_ids_by_meeting.get(meeting_id, [])


async def create_scheduled_meeting(
    session: AsyncSession,
    payload: ScheduledMeetingCreateRequest,
) -> tuple[ScheduledMeeting, list[int]]:
    starts_at = payload.starts_at.astimezone(timezone.utc)
    ends_at = payload.ends_at.astimezone(timezone.utc)
    employee_ids = sorted(payload.employee_ids)
    await _lock_and_validate_participants(session, set(employee_ids))
    if await scheduling_crud.has_overlapping_scheduled_meetings(
        session,
        set(employee_ids),
        starts_at,
        ends_at,
    ):
        raise MeetingConflictError(
            "One or more participants have a meeting scheduled during this time"
        )
    if await employees_exceed_daily_schedule_limit(
        session,
        set(employee_ids),
        starts_at,
        ends_at,
    ):
        raise MeetingConflictError(
            "One or more participants would exceed "
            f"{MAX_DAILY_SCHEDULE_HOURS} scheduled hours in a calendar day"
        )

    meeting = meeting_crud.create_scheduled_meeting(
        session,
        title=payload.title,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    try:
        await session.flush()
        await meeting_crud.replace_meeting_participants(
            session,
            meeting.meeting_id,
            employee_ids,
        )
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise MeetingConflictError(
            "Meeting could not be created because its data conflicts with the database"
        ) from error
    return meeting, employee_ids


async def update_scheduled_meeting(
    session: AsyncSession,
    meeting_id: int,
    payload: ScheduledMeetingUpdateRequest,
) -> tuple[ScheduledMeeting, list[int]]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise MeetingValidationError("At least one meeting field must be provided")
    if any(value is None for value in changes.values()):
        raise MeetingValidationError("Meeting fields cannot be null")

    meeting = await _get_meeting(session, meeting_id, for_update=True)
    current_ids_by_meeting = await meeting_crud.list_meeting_participant_ids(
        session,
        {meeting_id},
    )
    current_employee_ids = current_ids_by_meeting.get(meeting_id, [])
    employee_ids = sorted(
        payload.employee_ids
        if payload.employee_ids is not None
        else current_employee_ids
    )
    await _lock_and_validate_participants(
        session,
        set(current_employee_ids) | set(employee_ids),
    )

    starts_at = (
        payload.starts_at.astimezone(timezone.utc)
        if payload.starts_at is not None
        else meeting.starts_at
    )
    ends_at = (
        payload.ends_at.astimezone(timezone.utc)
        if payload.ends_at is not None
        else meeting.ends_at
    )
    if starts_at >= ends_at:
        raise MeetingValidationError("Meeting start must be before its end")
    if await scheduling_crud.has_overlapping_scheduled_meetings(
        session,
        set(employee_ids),
        starts_at,
        ends_at,
        exclude_meeting_id=meeting_id,
    ):
        raise MeetingConflictError(
            "One or more participants have a meeting scheduled during this time"
        )
    if await employees_exceed_daily_schedule_limit(
        session,
        set(employee_ids),
        starts_at,
        ends_at,
        exclude_meeting_id=meeting_id,
    ):
        raise MeetingConflictError(
            "One or more participants would exceed "
            f"{MAX_DAILY_SCHEDULE_HOURS} scheduled hours in a calendar day"
        )

    meeting_crud.update_scheduled_meeting(
        meeting,
        title=payload.title if payload.title is not None else meeting.title,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    if payload.employee_ids is not None:
        await meeting_crud.replace_meeting_participants(
            session,
            meeting_id,
            employee_ids,
        )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise MeetingConflictError(
            "Meeting could not be updated because its data conflicts with the database"
        ) from error
    return meeting, employee_ids


async def delete_scheduled_meeting(
    session: AsyncSession,
    meeting_id: int,
) -> None:
    meeting = await _get_meeting(session, meeting_id, for_update=True)
    employee_ids_by_meeting = await meeting_crud.list_meeting_participant_ids(
        session,
        {meeting_id},
    )
    await scheduling_crud.lock_employees_for_schedule(
        session,
        set(employee_ids_by_meeting.get(meeting_id, [])),
    )
    await meeting_crud.replace_meeting_participants(session, meeting_id, [])
    await session.delete(meeting)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise MeetingConflictError(
            "Meeting could not be deleted because its data conflicts with the database"
        ) from error
