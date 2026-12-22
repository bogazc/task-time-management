from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.models.tasks import Task
from app.routers.auth import require_admin_or_pm
from app.schemas.tasks import TaskCreateRequest, TaskResponse, TaskUpdateRequest
from app.services import tasks as task_service
from app.services.tasks import (
    TaskConflictError,
    TaskNotFoundError,
    TaskProjectNotFoundError,
    TaskServiceError,
    TaskValidationError,
)


router = APIRouter(tags=["tasks"])


def _task_response(task: Task, employee_ids: list[int]) -> TaskResponse:
    return TaskResponse(
        task_id=task.task_id,
        project_id=task.project_id,
        parent_task_id=task.parent_task_id,
        employee_ids=employee_ids,
        title=task.title,
        description=task.description,
        status=task.status,
        start_date=task.start_date,
        deadline=task.deadline,
        estimated_hours=task.estimated_hours,
    )


def _service_error_to_http(error: TaskServiceError) -> HTTPException:
    if isinstance(error, (TaskProjectNotFoundError, TaskNotFoundError)):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, TaskValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    if isinstance(error, TaskConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )
    raise error


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    payload: TaskCreateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.create_task(
            session,
            project_id,
            payload,
        )
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return _task_response(task, employee_ids)


@router.post(
    "/tasks/{parent_task_id}/subtasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_subtask(
    payload: TaskCreateRequest,
    parent_task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.create_subtask(
            session,
            parent_task_id,
            payload,
        )
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return _task_response(task, employee_ids)


@router.get(
    "/projects/{project_id}/tasks",
    response_model=list[TaskResponse],
)
async def list_project_tasks(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    try:
        tasks = await task_service.list_project_tasks(
            session,
            project_id,
            limit=limit,
            offset=offset,
        )
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return [_task_response(task, employee_ids) for task, employee_ids in tasks]


@router.get(
    "/tasks/{parent_task_id}/subtasks",
    response_model=list[TaskResponse],
)
async def list_subtasks(
    parent_task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    try:
        subtasks = await task_service.list_subtasks(
            session,
            parent_task_id,
            limit=limit,
            offset=offset,
        )
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return [
        _task_response(task, employee_ids)
        for task, employee_ids in subtasks
    ]


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.get_task(session, task_id)
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return _task_response(task, employee_ids)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    payload: TaskUpdateRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.update_task(
            session,
            task_id,
            payload,
        )
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
    return _task_response(task, employee_ids)


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> None:
    try:
        await task_service.delete_task(session, task_id)
    except TaskServiceError as error:
        raise _service_error_to_http(error) from error
