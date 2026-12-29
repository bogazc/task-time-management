from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import (
    get_current_employee,
    require_admin_or_pm,
    require_admin_pm_or_analyst,
)
from app.routers.task_helpers import (
    build_task_response,
    build_task_responses,
    service_error_to_http,
)
from app.schemas.tasks import (
    TaskCreateRequest,
    TaskResponse,
    TaskReviewApproveRequest,
    TaskReviewRejectRequest,
    TaskReviewSubmitRequest,
    TaskStatus,
    TaskStatusUpdateRequest,
    TaskUpdateRequest,
)
from app.services import tasks as task_service
from app.services.tasks import TaskServiceError


router = APIRouter(tags=["tasks"])


@router.get("/me/tasks", response_model=list[TaskResponse])
async def list_my_tasks(
    employee: Employee = Depends(get_current_employee),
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
    return await build_task_responses(session, tasks)


@router.get("/me/tasks/available", response_model=list[TaskResponse])
async def list_available_tasks(
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
    required_technology_id: int | None = Query(
        default=None,
        ge=1,
        le=MAX_POSTGRES_INTEGER,
    ),
    project_id: int | None = Query(
        default=None,
        ge=1,
        le=MAX_POSTGRES_INTEGER,
    ),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    tasks = await task_service.list_available_employee_tasks(
        session,
        employee.employee_id,
        required_technology_id=required_technology_id,
        project_id=project_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )
    return await build_task_responses(session, tasks)


@router.post(
    "/me/tasks/{task_id}/claim",
    response_model=TaskResponse,
)
async def claim_my_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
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
    return await build_task_response(session, task, employee_ids)


@router.post(
    "/me/tasks/{task_id}/unclaim",
    response_model=TaskResponse,
)
async def unclaim_my_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.unclaim_employee_task(
            session,
            task_id,
            employee.employee_id,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.post(
    "/me/tasks/{task_id}/submit-review",
    response_model=TaskResponse,
)
async def submit_my_task_for_review(
    payload: TaskReviewSubmitRequest | None = None,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.submit_task_for_review(
            session,
            task_id,
            employee.employee_id,
            comment=payload.comment if payload is not None else None,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.patch(
    "/me/tasks/{task_id}/status",
    response_model=TaskResponse,
)
async def update_my_task_status(
    payload: TaskStatusUpdateRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(get_current_employee),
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
    return await build_task_response(session, task, employee_ids)


@router.post(
    "/tasks/{task_id}/review/approve",
    response_model=TaskResponse,
)
async def approve_task_review(
    payload: TaskReviewApproveRequest | None = None,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    reviewer: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.approve_task_review(
            session,
            task_id,
            reviewer.employee_id,
            comment=payload.comment if payload is not None else None,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.post(
    "/tasks/{task_id}/review/reject",
    response_model=TaskResponse,
)
async def reject_task_review(
    payload: TaskReviewRejectRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    reviewer: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.reject_task_review(
            session,
            task_id,
            reviewer.employee_id,
            comment=payload.comment,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    payload: TaskCreateRequest,
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_pm_or_analyst),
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
    return await build_task_response(session, task, employee_ids)


@router.get(
    "/projects/{project_id}/tasks",
    response_model=list[TaskResponse],
)
async def list_project_tasks(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_pm_or_analyst),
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
    return await build_task_responses(session, tasks)


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_pm_or_analyst),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    try:
        task, employee_ids = await task_service.get_task(session, task_id)
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    payload: TaskUpdateRequest,
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(require_admin_pm_or_analyst),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    if payload.status == "DONE" and employee.system_role == "ANALYST":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Task completion must be approved by a project manager or administrator",
        )
    try:
        task, employee_ids = await task_service.update_task(
            session,
            task_id,
            payload,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task(
    task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    _: Employee = Depends(require_admin_pm_or_analyst),
    session: AsyncSession = Depends(get_db),
) -> None:
    try:
        await task_service.delete_task(session, task_id)
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
