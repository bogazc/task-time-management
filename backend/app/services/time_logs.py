from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import tasks as task_crud
from app.crud import time_logs as time_log_crud
from app.models.tasks import TimeLog
from app.schemas.time_logs import TimeLogCreateRequest, TimeLogUpdateRequest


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


async def list_employee_time_logs(
    session: AsyncSession,
    employee_id: int,
    *,
    limit: int,
    offset: int,
) -> list[TimeLog]:
    return await time_log_crud.list_employee_time_logs(
        session,
        employee_id,
        limit=limit,
        offset=offset,
    )


async def list_task_time_logs(
    session: AsyncSession,
    task_id: int,
    *,
    limit: int,
    offset: int,
) -> list[TimeLog]:
    if await task_crud.get_task(session, task_id) is None:
        raise TimeLogTaskNotFoundError("Task not found")
    return await time_log_crud.list_task_time_logs(
        session,
        task_id,
        limit=limit,
        offset=offset,
    )


async def create_employee_time_log(
    session: AsyncSession,
    employee_id: int,
    payload: TimeLogCreateRequest,
) -> TimeLog:
    task = await task_crud.get_task_for_update(session, payload.task_id)
    if task is None:
        raise TimeLogTaskNotFoundError("Task not found")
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
