from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import scheduling as scheduling_crud
from app.models.meetings import ScheduledMeeting
from app.models.tasks import Task, TaskScheduleBlock
from app.schemas.scheduling import (
    TaskScheduleBlockCreateRequest,
    TaskScheduleBlockUpdateRequest,
)


CALENDAR_TIMEZONE = ZoneInfo("Europe/Warsaw")
MAX_DAILY_SCHEDULE_HOURS = 8
MAX_DAILY_SCHEDULE_DURATION = timedelta(hours=MAX_DAILY_SCHEDULE_HOURS)


class SchedulingServiceError(Exception):
    pass


class SchedulingNotFoundError(SchedulingServiceError):
    pass


class SchedulingValidationError(SchedulingServiceError):
    pass


class SchedulingConflictError(SchedulingServiceError):
    pass


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise SchedulingValidationError(
            "Schedule timestamps must include a timezone"
        )
    return value.astimezone(timezone.utc)


def _split_by_calendar_day(
    starts_at: datetime,
    ends_at: datetime,
) -> list[tuple[datetime, datetime, datetime, datetime]] | None:
    intervals: list[tuple[datetime, datetime, datetime, datetime]] = []
    interval_start = starts_at
    while interval_start < ends_at:
        local_date = interval_start.astimezone(CALENDAR_TIMEZONE).date()
        day_start = datetime.combine(
            local_date,
            time.min,
            tzinfo=CALENDAR_TIMEZONE,
        ).astimezone(timezone.utc)
        next_day_start = datetime.combine(
            local_date + timedelta(days=1),
            time.min,
            tzinfo=CALENDAR_TIMEZONE,
        ).astimezone(timezone.utc)
        interval_end = min(ends_at, next_day_start)
        if interval_end - interval_start > MAX_DAILY_SCHEDULE_DURATION:
            return None
        intervals.append(
            (day_start, next_day_start, interval_start, interval_end)
        )
        interval_start = interval_end
    return intervals


async def employees_exceed_daily_schedule_limit(
    session: AsyncSession,
    employee_ids: set[int],
    starts_at: datetime,
    ends_at: datetime,
    *,
    exclude_schedule_block_id: int | None = None,
    exclude_meeting_id: int | None = None,
) -> set[int]:
    if not employee_ids:
        return set()

    daily_intervals = _split_by_calendar_day(starts_at, ends_at)
    if daily_intervals is None:
        return set(employee_ids)

    query_start = daily_intervals[0][0]
    query_end = daily_intervals[-1][1]
    existing_intervals = await scheduling_crud.list_employee_schedule_intervals(
        session,
        employee_ids,
        query_start,
        query_end,
        exclude_schedule_block_id=exclude_schedule_block_id,
        exclude_meeting_id=exclude_meeting_id,
    )
    exceeded_employee_ids = set()
    for employee_id in employee_ids:
        for day_start, day_end, scheduled_start, scheduled_end in daily_intervals:
            scheduled_duration = scheduled_end - scheduled_start
            for existing_start, existing_end in existing_intervals[employee_id]:
                overlap_start = max(day_start, existing_start)
                overlap_end = min(day_end, existing_end)
                if overlap_start < overlap_end:
                    scheduled_duration += overlap_end - overlap_start
            if scheduled_duration > MAX_DAILY_SCHEDULE_DURATION:
                exceeded_employee_ids.add(employee_id)
                break
    return exceeded_employee_ids


def _validate_task_date_range(
    task: Task,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    local_start_date = starts_at.astimezone(CALENDAR_TIMEZONE).date()
    last_instant = ends_at - timedelta(microseconds=1)
    local_end_date = last_instant.astimezone(CALENDAR_TIMEZONE).date()
    if local_start_date < task.start_date or local_end_date > task.deadline:
        raise SchedulingValidationError(
            "Task schedule blocks must fall within the task start and deadline dates"
        )


async def _get_task(
    session: AsyncSession,
    task_id: int,
    *,
    for_update: bool = False,
) -> Task:
    task = await scheduling_crud.get_task_for_scheduling(
        session,
        task_id,
        for_update=for_update,
    )
    if task is None:
        raise SchedulingNotFoundError("Task not found")
    return task


async def list_task_schedule_blocks(
    session: AsyncSession,
    task_id: int,
) -> list[TaskScheduleBlock]:
    await _get_task(session, task_id)
    return await scheduling_crud.list_task_schedule_blocks(session, task_id)


async def list_employee_schedule(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> tuple[list[tuple[TaskScheduleBlock, str]], list[ScheduledMeeting]]:
    starts_at = _as_utc(starts_at)
    ends_at = _as_utc(ends_at)
    if starts_at >= ends_at:
        raise SchedulingValidationError("Schedule start must be before its end")
    if not await scheduling_crud.employee_exists_for_scheduling(
        session,
        employee_id,
    ):
        raise SchedulingNotFoundError("Employee not found")

    task_entries = await scheduling_crud.list_employee_task_schedule_entries(
        session,
        employee_id,
        starts_at,
        ends_at,
    )
    meeting_entries = await scheduling_crud.list_employee_meeting_schedule_entries(
        session,
        employee_id,
        starts_at,
        ends_at,
    )
    return task_entries, meeting_entries


async def create_task_schedule_block(
    session: AsyncSession,
    task_id: int,
    payload: TaskScheduleBlockCreateRequest,
) -> TaskScheduleBlock:
    task = await _get_task(session, task_id, for_update=True)
    starts_at = _as_utc(payload.starts_at)
    ends_at = _as_utc(payload.ends_at)
    _validate_task_date_range(task, starts_at, ends_at)

    await scheduling_crud.lock_employees_for_schedule(
        session,
        {payload.employee_id},
    )
    assignment = await scheduling_crud.get_active_task_assignment(
        session,
        task_id,
        payload.employee_id,
    )
    if assignment is None:
        raise SchedulingValidationError(
            "Employee must be active and assigned to this task"
        )

    if await scheduling_crud.has_overlapping_task_schedule_block(
        session,
        payload.employee_id,
        starts_at,
        ends_at,
    ):
        raise SchedulingConflictError(
            "Employee already has a task scheduled during this time"
        )
    if await scheduling_crud.has_overlapping_scheduled_meeting(
        session,
        payload.employee_id,
        starts_at,
        ends_at,
    ):
        raise SchedulingConflictError(
            "Employee already has a meeting scheduled during this time"
        )
    if await employees_exceed_daily_schedule_limit(
        session,
        {payload.employee_id},
        starts_at,
        ends_at,
    ):
        raise SchedulingConflictError(
            "Employee cannot be scheduled for more than "
            f"{MAX_DAILY_SCHEDULE_HOURS} hours in a calendar day"
        )

    block = scheduling_crud.create_task_schedule_block(
        session,
        task_id=task.task_id,
        project_id=task.project_id,
        employee_id=payload.employee_id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise SchedulingConflictError(
            "Task schedule block could not be saved"
        ) from error
    return block


async def update_task_schedule_block(
    session: AsyncSession,
    schedule_block_id: int,
    payload: TaskScheduleBlockUpdateRequest,
) -> TaskScheduleBlock:
    changes = payload.model_dump(exclude_unset=True)
    if any(value is None for value in changes.values()):
        raise SchedulingValidationError("Schedule timestamps cannot be null")

    block = await scheduling_crud.get_task_schedule_block_for_update(
        session,
        schedule_block_id,
    )
    if block is None:
        raise SchedulingNotFoundError("Task schedule block not found")
    task = await _get_task(session, block.task_id, for_update=True)
    await scheduling_crud.lock_employees_for_schedule(
        session,
        {block.employee_id},
    )

    starts_at = _as_utc(
        payload.starts_at if payload.starts_at is not None else block.starts_at
    )
    ends_at = _as_utc(
        payload.ends_at if payload.ends_at is not None else block.ends_at
    )
    if starts_at >= ends_at:
        raise SchedulingValidationError("Schedule start must be before its end")
    _validate_task_date_range(task, starts_at, ends_at)

    assignment = await scheduling_crud.get_active_task_assignment(
        session,
        block.task_id,
        block.employee_id,
    )
    if assignment is None:
        raise SchedulingConflictError(
            "Employee is no longer active or assigned to this task"
        )

    if await scheduling_crud.has_overlapping_task_schedule_block(
        session,
        block.employee_id,
        starts_at,
        ends_at,
        exclude_schedule_block_id=block.schedule_block_id,
    ):
        raise SchedulingConflictError(
            "Employee already has a task scheduled during this time"
        )
    if await scheduling_crud.has_overlapping_scheduled_meeting(
        session,
        block.employee_id,
        starts_at,
        ends_at,
    ):
        raise SchedulingConflictError(
            "Employee already has a meeting scheduled during this time"
        )
    if await employees_exceed_daily_schedule_limit(
        session,
        {block.employee_id},
        starts_at,
        ends_at,
        exclude_schedule_block_id=block.schedule_block_id,
    ):
        raise SchedulingConflictError(
            "Employee cannot be scheduled for more than "
            f"{MAX_DAILY_SCHEDULE_HOURS} hours in a calendar day"
        )

    scheduling_crud.update_task_schedule_block(
        block,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise SchedulingConflictError(
            "Task schedule block could not be updated"
        ) from error
    return block


async def delete_task_schedule_block(
    session: AsyncSession,
    schedule_block_id: int,
) -> None:
    block = await scheduling_crud.get_task_schedule_block_for_update(
        session,
        schedule_block_id,
    )
    if block is None:
        raise SchedulingNotFoundError("Task schedule block not found")
    await session.delete(block)
    await session.commit()
