from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.models.tasks import TaskScheduleBlock
from app.routers.auth import require_admin_or_pm
from app.schemas.scheduling import (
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
