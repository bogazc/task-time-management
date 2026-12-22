from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import subtasks as subtask_crud
from app.crud import tasks as task_crud
from app.models.tasks import Task
from app.schemas.tasks import TaskCreateRequest
from app.services import tasks as task_service
from app.services.tasks import (
    TaskConflictError,
    TaskNotFoundError,
    TaskValidationError,
)

MAX_SUBTASKS_PER_PARENT = 10


async def create_subtask(
    session: AsyncSession,
    parent_task_id: int,
    payload: TaskCreateRequest,
) -> tuple[Task, list[int]]:
    parent = await task_crud.get_task_for_update(session, parent_task_id)
    if parent is None:
        raise TaskNotFoundError("Parent task not found")
    if parent.parent_task_id is not None:
        raise TaskValidationError("Subtasks cannot have their own subtasks")
    if (
        await subtask_crud.count_task_subtasks(session, parent_task_id)
        >= MAX_SUBTASKS_PER_PARENT
    ):
        raise TaskConflictError(
            f"A task cannot have more than {MAX_SUBTASKS_PER_PARENT} subtasks"
        )

    task_service.validate_subtask_against_parent(
        parent,
        payload.start_date,
        payload.deadline,
        payload.estimated_hours,
        payload.status,
    )
    existing_subtask_estimate = (
        await subtask_crud.get_task_subtask_estimated_hours(
            session,
            parent_task_id,
        )
    )
    if existing_subtask_estimate + payload.estimated_hours > parent.estimated_hours:
        raise TaskValidationError(
            "Direct subtask estimates cannot exceed the parent task estimate"
        )

    return await task_service.create_task(
        session,
        parent.project_id,
        payload,
        parent_task_id=parent_task_id,
    )


async def list_subtasks(
    session: AsyncSession,
    parent_task_id: int,
    *,
    limit: int,
    offset: int,
) -> list[tuple[Task, list[int]]]:
    if await task_crud.get_task(session, parent_task_id) is None:
        raise TaskNotFoundError("Parent task not found")

    subtasks = await subtask_crud.list_task_subtasks(
        session,
        parent_task_id,
        limit=limit,
        offset=offset,
    )
    employees_by_task = await task_crud.list_task_employee_ids(
        session,
        {task.task_id for task in subtasks},
    )
    return [
        (task, employees_by_task.get(task.task_id, []))
        for task in subtasks
    ]
