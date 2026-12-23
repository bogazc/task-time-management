from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import require_admin_or_pm, require_worker
from app.routers.task_helpers import service_error_to_http, task_response
from app.schemas.tasks import (
    TaskCreateRequest,
    TaskResponse,
    TaskStatusUpdateRequest,
    TaskUpdateRequest,
)
from app.services import tasks as task_service
from app.services.tasks import TaskServiceError


router = APIRouter(tags=["tasks"])


@router.get("/me/tasks", response_model=list[TaskResponse])
async def list_my_tasks(
    employee: Employee = Depends(require_worker),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    tasks = await task_service.list_employee_assigned_tasks(
        session,
        employee.employee_id,
        limit=limit,
        offset=offset,
    )
    return [task_response(task, employee_ids) for task, employee_ids in tasks]


@router.get("/me/tasks/available", response_model=list[TaskResponse])
async def list_available_tasks(
    employee: Employee = Depends(require_worker),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    tasks = await task_service.list_available_employee_tasks(
        session,
        employee.employee_id,
        limit=limit,
        offset=offset,
    )
    return [task_response(task, employee_ids) for task, employee_ids in tasks]


@router.post(
    "/me/tasks/{task_id}/claim",
    response_model=TaskResponse,
)
async def claim_my_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(require_worker),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.claim_employee_task(
            session,
            task_id,
            employee.employee_id,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


@router.patch(
    "/me/tasks/{task_id}/status",
    response_model=TaskResponse,
)
async def update_my_task_status(
    payload: TaskStatusUpdateRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(require_worker),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.update_employee_task_status(
            session,
            task_id,
            employee.employee_id,
            payload.status,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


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
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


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
        raise service_error_to_http(error) from error
    return [task_response(task, employee_ids) for task, employee_ids in tasks]


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.get_task(session, task_id)
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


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
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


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
        raise service_error_to_http(error) from error
