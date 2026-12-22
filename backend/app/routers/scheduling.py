from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.models.tasks import TaskScheduleBlock
from app.routers.auth import require_admin_or_pm
from app.schemas.scheduling import (
    EmployeeMeetingScheduleEntryResponse,
    EmployeeScheduleEntryResponse,
    EmployeeTaskScheduleEntryResponse,
    TaskScheduleBlockCreateRequest,
    TaskScheduleBlockResponse,
    TaskScheduleBlockUpdateRequest,
)
from app.services import scheduling as scheduling_service
from app.services.scheduling import (
    SchedulingConflictError,
    SchedulingNotFoundError,
    SchedulingServiceError,
    SchedulingValidationError,
)


router = APIRouter(tags=["scheduling"])


def _to_http_error(error: SchedulingServiceError) -> HTTPException:
    if isinstance(error, SchedulingNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, SchedulingValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    if isinstance(error, SchedulingConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )
    raise error


def _response(block: TaskScheduleBlock) -> TaskScheduleBlockResponse:
    return TaskScheduleBlockResponse.model_validate(block)


@router.get(
    "/employees/{employee_id}/schedule",
    response_model=list[EmployeeScheduleEntryResponse],
)
async def list_employee_schedule(
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    starts_at: AwareDatetime = Query(alias="from"),
    ends_at: AwareDatetime = Query(alias="to"),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeScheduleEntryResponse]:
    try:
        task_entries, meeting_entries = await scheduling_service.list_employee_schedule(
            session,
            employee_id,
            starts_at,
            ends_at,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error

    entries: list[
        tuple[datetime, str, int, EmployeeScheduleEntryResponse]
    ] = []
    entries.extend(
        (
            block.starts_at,
            "TASK",
            block.schedule_block_id,
            EmployeeTaskScheduleEntryResponse(
                entry_type="TASK",
                schedule_block_id=block.schedule_block_id,
                task_id=block.task_id,
                project_id=block.project_id,
                employee_id=block.employee_id,
                title=title,
                starts_at=block.starts_at,
                ends_at=block.ends_at,
            ),
        )
        for block, title in task_entries
    )
    entries.extend(
        (
            meeting.starts_at,
            "MEETING",
            meeting.meeting_id,
            EmployeeMeetingScheduleEntryResponse(
                entry_type="MEETING",
                meeting_id=meeting.meeting_id,
                employee_id=employee_id,
                title=meeting.title,
                starts_at=meeting.starts_at,
                ends_at=meeting.ends_at,
            ),
        )
        for meeting in meeting_entries
    )
    entries.sort(key=lambda entry: entry[:3])
    return [entry[3] for entry in entries]


@router.get(
    "/tasks/{task_id}/schedule-blocks",
    response_model=list[TaskScheduleBlockResponse],
)
async def list_task_schedule_blocks(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[TaskScheduleBlockResponse]:
    try:
        blocks = await scheduling_service.list_task_schedule_blocks(
            session,
            task_id,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error
    return [_response(block) for block in blocks]


@router.post(
    "/tasks/{task_id}/schedule-blocks",
    response_model=TaskScheduleBlockResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_schedule_block(
    payload: TaskScheduleBlockCreateRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskScheduleBlockResponse:
    try:
        block = await scheduling_service.create_task_schedule_block(
            session,
            task_id,
            payload,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error
    return _response(block)


@router.patch(
    "/task-schedule-blocks/{schedule_block_id}",
    response_model=TaskScheduleBlockResponse,
)
async def update_task_schedule_block(
    payload: TaskScheduleBlockUpdateRequest,
    schedule_block_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskScheduleBlockResponse:
    try:
        block = await scheduling_service.update_task_schedule_block(
            session,
            schedule_block_id,
            payload,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error
    return _response(block)


@router.delete(
    "/task-schedule-blocks/{schedule_block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task_schedule_block(
    schedule_block_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    try:
        await scheduling_service.delete_task_schedule_block(
            session,
            schedule_block_id,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error
