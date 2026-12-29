from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import tasks as task_crud
from app.crud import time_logs as time_log_crud
from app.models.tasks import TimeLog
from app.schemas.time_logs import TimeLogCreateRequest, TimeLogUpdateRequest

LOGGABLE_TASK_STATUSES = frozenset({"TODO", "IN_PROGRESS", "REVIEW"})


class TimeLogServiceError(Exception):
    pass


class TimeLogNotFoundError(TimeLogServiceError):
    pass


class TimeLogTaskNotFoundError(TimeLogServiceError):
    pass


class TimeLogPermissionError(TimeLogServiceError):
    pass


class TimeLogConflictError(TimeLogServiceError):
    pass


class TimeLogValidationError(TimeLogServiceError):
    pass


def _validate_date_range(
    date_from: date | None,
    date_to: date | None,
) -> None:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise TimeLogValidationError(
            "Filter start date must not be after its end date"
        )


def _validate_work_date(work_date: date) -> None:
    if work_date > date.today():
        raise TimeLogValidationError("Work date cannot be in the future")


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
    _validate_date_range(date_from, date_to)
    return await time_log_crud.list_employee_time_logs(
        session,
        employee_id,
        date_from=date_from,
        date_to=date_to,
        task_id=task_id,
        limit=limit,
        offset=offset,
    )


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
    _validate_date_range(date_from, date_to)
    if await task_crud.get_task(session, task_id) is None:
        raise TimeLogTaskNotFoundError("Task not found")
    return await time_log_crud.list_task_time_logs(
        session,
        task_id,
        date_from=date_from,
        date_to=date_to,
        employee_id=employee_id,
        limit=limit,
        offset=offset,
    )


async def create_employee_time_log(
    session: AsyncSession,
    employee_id: int,
    payload: TimeLogCreateRequest,
) -> TimeLog:
    _validate_work_date(payload.work_date)
    task = await task_crud.get_task_for_update(session, payload.task_id)
    if task is None:
        raise TimeLogTaskNotFoundError("Task not found")
    if task.status not in LOGGABLE_TASK_STATUSES:
        raise TimeLogConflictError(
            f"Time cannot be logged for tasks in {task.status} status"
        )
    if not await time_log_crud.employee_is_assigned_to_task(
        session,
        task.task_id,
        employee_id,
    ):
        raise TimeLogPermissionError(
            "You can only log time for tasks assigned to you"
        )

    time_log = time_log_crud.create_time_log(
        session,
        task_id=task.task_id,
        employee_id=employee_id,
        work_date=payload.work_date,
        hours_spent=payload.hours_spent,
        work_description=payload.work_description,
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TimeLogConflictError("Time log could not be created") from error
    return time_log


async def update_time_log(
    session: AsyncSession,
    time_log_id: int,
    employee_id: int,
    payload: TimeLogUpdateRequest,
    *,
    can_manage_all: bool,
) -> TimeLog:
    if payload.work_date is not None:
        _validate_work_date(payload.work_date)
    time_log = await time_log_crud.get_time_log_for_update(
        session,
        time_log_id,
    )
    if time_log is None:
        raise TimeLogNotFoundError("Time log not found")
    if not can_manage_all and time_log.employee_id != employee_id:
        raise TimeLogPermissionError("You can only update your own time logs")

    time_log_crud.update_time_log(
        time_log,
        payload.model_dump(exclude_unset=True),
    )
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TimeLogConflictError("Time log could not be updated") from error
    return time_log


async def delete_time_log(
    session: AsyncSession,
    time_log_id: int,
    employee_id: int,
    *,
    can_manage_all: bool,
) -> None:
    time_log = await time_log_crud.get_time_log_for_update(
        session,
        time_log_id,
    )
    if time_log is None:
        raise TimeLogNotFoundError("Time log not found")
    if not can_manage_all and time_log.employee_id != employee_id:
        raise TimeLogPermissionError("You can only delete your own time logs")

    await session.delete(time_log)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TimeLogConflictError("Time log could not be deleted") from error
