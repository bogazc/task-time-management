from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import scheduling as scheduling_crud
from app.models.meetings import ScheduledMeeting
from app.models.tasks import Task

CALENDAR_TIMEZONE = ZoneInfo("Europe/Warsaw")
MAX_DAILY_SCHEDULE_HOURS = 8
MAX_DAILY_SCHEDULE_DURATION = timedelta(hours=MAX_DAILY_SCHEDULE_HOURS)


class SchedulingServiceError(Exception):
    pass


class SchedulingNotFoundError(SchedulingServiceError):
    pass


class SchedulingValidationError(SchedulingServiceError):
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
    exclude_meeting_id: int | None = None,
) -> set[int]:
    if not employee_ids:
        return set()

    daily_intervals = _split_by_calendar_day(starts_at, ends_at)
    if daily_intervals is None:
        return set(employee_ids)

    existing_intervals = await scheduling_crud.list_employee_schedule_intervals(
        session,
        employee_ids,
        daily_intervals[0][0],
        daily_intervals[-1][1],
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


async def list_employee_schedule(
    session: AsyncSession,
    employee_id: int,
    starts_at: datetime,
    ends_at: datetime,
) -> tuple[list[Task], list[ScheduledMeeting]]:
    starts_at = _as_utc(starts_at)
    ends_at = _as_utc(ends_at)
    if starts_at >= ends_at:
        raise SchedulingValidationError("Schedule start must be before its end")
    if not await scheduling_crud.employee_exists_for_scheduling(
        session,
        employee_id,
    ):
        raise SchedulingNotFoundError("Employee not found")

    start_date = starts_at.astimezone(CALENDAR_TIMEZONE).date()
    last_instant = ends_at - timedelta(microseconds=1)
    end_date = last_instant.astimezone(CALENDAR_TIMEZONE).date()
    task_entries = await scheduling_crud.list_employee_task_schedule_entries(
        session,
        employee_id,
        start_date,
        end_date,
    )
    meeting_entries = await scheduling_crud.list_employee_meeting_schedule_entries(
        session,
        employee_id,
        starts_at,
        ends_at,
    )
    return task_entries, meeting_entries
