from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.models.tasks import TimeLog
from app.routers.auth import (
    WORKER_ROLES,
    get_current_employee,
    require_admin_or_pm,
)
from app.schemas.time_logs import (
    TimeLogCreateRequest,
    TimeLogResponse,
    TimeLogUpdateRequest,
)
from app.services import time_logs as time_log_service
from app.services.time_logs import (
    TimeLogConflictError,
    TimeLogNotFoundError,
    TimeLogPermissionError,
    TimeLogServiceError,
    TimeLogTaskNotFoundError,
    TimeLogValidationError,
)

router = APIRouter(tags=["time-logs"])


def _to_http_error(error: TimeLogServiceError) -> HTTPException:
    if isinstance(error, (TimeLogNotFoundError, TimeLogTaskNotFoundError)):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, TimeLogValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    if isinstance(error, TimeLogPermissionError):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )
    if isinstance(error, TimeLogConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )
    raise error


def _response(time_log: TimeLog) -> TimeLogResponse:
    return TimeLogResponse.model_validate(time_log)


@router.get("/me/time-logs", response_model=list[TimeLogResponse])
async def list_my_time_logs(
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    task_id: int | None = Query(default=None, ge=1, le=MAX_POSTGRES_INTEGER),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TimeLogResponse]:
    try:
        logs = await time_log_service.list_employee_time_logs(
            session,
            employee.employee_id,
            date_from=date_from,
            date_to=date_to,
            task_id=task_id,
            limit=limit,
            offset=offset,
        )
    except TimeLogServiceError as error:
        raise _to_http_error(error) from error
    return [_response(time_log) for time_log in logs]


@router.post(
    "/me/time-logs",
    response_model=TimeLogResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_my_time_log(
    payload: TimeLogCreateRequest,
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> TimeLogResponse:
    try:
        time_log = await time_log_service.create_employee_time_log(
            session,
            employee.employee_id,
            payload,
        )
    except TimeLogServiceError as error:
        raise _to_http_error(error) from error
    return _response(time_log)


@router.get(
    "/tasks/{task_id}/time-logs",
    response_model=list[TimeLogResponse],
)
async def list_task_time_logs(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    employee_id: int | None = Query(default=None, ge=1, le=MAX_POSTGRES_INTEGER),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TimeLogResponse]:
    try:
        logs = await time_log_service.list_task_time_logs(
            session,
            task_id,
            date_from=date_from,
            date_to=date_to,
            employee_id=employee_id,
            limit=limit,
            offset=offset,
        )
    except TimeLogServiceError as error:
        raise _to_http_error(error) from error
    return [_response(time_log) for time_log in logs]


@router.patch(
    "/time-logs/{time_log_id}",
    response_model=TimeLogResponse,
)
async def update_time_log(
    payload: TimeLogUpdateRequest,
    time_log_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> TimeLogResponse:
    can_manage_all = employee.system_role in {"ADMIN", "PM"}
    if not can_manage_all and employee.system_role not in WORKER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Time log access is not permitted",
        )
    try:
        time_log = await time_log_service.update_time_log(
            session,
            time_log_id,
            employee.employee_id,
            payload,
            can_manage_all=can_manage_all,
        )
    except TimeLogServiceError as error:
        raise _to_http_error(error) from error
    return _response(time_log)


@router.delete(
    "/time-logs/{time_log_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_time_log(
    time_log_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> None:
    can_manage_all = employee.system_role in {"ADMIN", "PM"}
    if not can_manage_all and employee.system_role not in WORKER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Time log access is not permitted",
        )
    try:
        await time_log_service.delete_time_log(
            session,
            time_log_id,
            employee.employee_id,
            can_manage_all=can_manage_all,
        )
    except TimeLogServiceError as error:
        raise _to_http_error(error) from error
