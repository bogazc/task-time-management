from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import tasks as task_crud
from app.models.tasks import Task
from app.schemas.tasks import TaskResponse
from app.services.tasks import (
    TaskConflictError,
    TaskNotFoundError,
    TaskPermissionError,
    TaskProjectNotFoundError,
    TaskServiceError,
    TaskValidationError,
)


def task_response(
    task: Task,
    employee_ids: list[int],
    *,
    project_technology_architect_notes: str | None = None,
    project_technology_reference_url: str | None = None,
) -> TaskResponse:
    return TaskResponse(
        task_id=task.task_id,
        project_id=task.project_id,
        parent_task_id=task.parent_task_id,
        required_technology_id=task.required_technology_id,
        employee_ids=employee_ids,
        title=task.title,
        description=task.description,
        acceptance_criteria=task.acceptance_criteria,
        required_technology_guidelines=(
            task.required_technology.recommendation_guidelines
            if task.required_technology is not None
            else None
        ),
        project_technology_architect_notes=project_technology_architect_notes,
        project_technology_reference_url=project_technology_reference_url,
        status=task.status,
        start_date=task.start_date,
        deadline=task.deadline,
        estimated_hours=task.estimated_hours,
        review_requested_at=task.review_requested_at,
        review_requested_by_id=task.review_requested_by_id,
        reviewed_at=task.reviewed_at,
        reviewed_by_id=task.reviewed_by_id,
        review_notes=task.review_notes,
    )


async def build_task_response(
    session: AsyncSession,
    task: Task,
    employee_ids: list[int],
) -> TaskResponse:
    notes_map = await task_crud.list_project_tech_notes_for_tasks(session, [task])
    architect_notes, reference_url = (
        notes_map.get((task.project_id, task.required_technology_id), (None, None))
        if task.required_technology_id is not None
        else (None, None)
    )
    return task_response(
        task,
        employee_ids,
        project_technology_architect_notes=architect_notes,
        project_technology_reference_url=reference_url,
    )


async def build_task_responses(
    session: AsyncSession,
    task_pairs: list[tuple[Task, list[int]]],
) -> list[TaskResponse]:
    notes_map = await task_crud.list_project_tech_notes_for_tasks(
        session,
        [task for task, _ in task_pairs],
    )
    responses: list[TaskResponse] = []
    for task, employee_ids in task_pairs:
        architect_notes, reference_url = (
            notes_map.get(
                (task.project_id, task.required_technology_id),
                (None, None),
            )
            if task.required_technology_id is not None
            else (None, None)
        )
        responses.append(
            task_response(
                task,
                employee_ids,
                project_technology_architect_notes=architect_notes,
                project_technology_reference_url=reference_url,
            )
        )
    return responses


def service_error_to_http(error: TaskServiceError) -> HTTPException:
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
    if isinstance(error, TaskPermissionError):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(error),
        )
    if isinstance(error, TaskConflictError):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(error),
        )
    raise error
