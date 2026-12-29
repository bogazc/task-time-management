from fastapi import HTTPException, status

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


def task_response(task: Task, employee_ids: list[int]) -> TaskResponse:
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
