from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import require_admin_or_pm
from app.routers.task_helpers import service_error_to_http, task_response
from app.schemas.tasks import TaskCreateRequest, TaskResponse
from app.services import subtasks as subtask_service
from app.services.tasks import TaskServiceError

router = APIRouter(tags=["subtasks"])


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
        task, employee_ids = await subtask_service.create_subtask(
            session,
            parent_task_id,
            payload,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return task_response(task, employee_ids)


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
        subtasks = await subtask_service.list_subtasks(
            session,
            parent_task_id,
            limit=limit,
            offset=offset,
        )
    except TaskServiceError as error:
        raise service_error_to_http(error) from error
    return [
        task_response(task, employee_ids)
        for task, employee_ids in subtasks
    ]
