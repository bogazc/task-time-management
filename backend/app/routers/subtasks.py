from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.crud import tasks as task_crud
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import require_admin_pm_analyst_or_developer
from app.routers.task_helpers import (
    build_task_response,
    build_task_responses,
    service_error_to_http,
)
from app.schemas.tasks import TaskCreateRequest, TaskResponse
from app.services import subtasks as subtask_service
from app.services.tasks import TaskServiceError

router = APIRouter(tags=["subtasks"])


async def _ensure_developer_project_access(
    session: AsyncSession,
    parent_task_id: int,
    employee: Employee,
) -> None:
    if employee.system_role != "DEVELOPER":
        return
    parent = await task_crud.get_task(session, parent_task_id)
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent task not found",
        )
    active_members = await task_crud.get_active_project_member_ids(
        session,
        parent.project_id,
        {employee.employee_id},
    )
    if employee.employee_id not in active_members:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must be an active member of the project to manage subtasks",
        )


@router.post(
    "/tasks/{parent_task_id}/subtasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_subtask(
    payload: TaskCreateRequest,
    parent_task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(require_admin_pm_analyst_or_developer),
    session: AsyncSession = Depends(get_db),
) -> TaskResponse:
    await _ensure_developer_project_access(session, parent_task_id, employee)
    try:
        task, employee_ids = await subtask_service.create_subtask(
            session,
            parent_task_id,
            payload,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_response(session, task, employee_ids)


@router.get(
    "/tasks/{parent_task_id}/subtasks",
    response_model=list[TaskResponse],
)
async def list_subtasks(
    parent_task_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    employee: Employee = Depends(require_admin_pm_analyst_or_developer),
    session: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[TaskResponse]:
    await _ensure_developer_project_access(session, parent_task_id, employee)
    try:
        subtasks = await subtask_service.list_subtasks(
            session,
            parent_task_id,
            limit=limit,
            offset=offset,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return await build_task_responses(session, subtasks)
