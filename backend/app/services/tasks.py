from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import projects as project_crud
from app.crud import tasks as task_crud
from app.models.projects import Project
from app.models.tasks import Task
from app.schemas.tasks import TaskCreateRequest, TaskUpdateRequest


class TaskServiceError(Exception):
    pass


class TaskProjectNotFoundError(TaskServiceError):
    pass


class TaskNotFoundError(TaskServiceError):
    pass


class TaskValidationError(TaskServiceError):
    pass


class TaskConflictError(TaskServiceError):
    pass


def _validate_task_dates(
    project: Project,
    start_date: date,
    deadline: date,
) -> None:
    if start_date > deadline:
        raise TaskValidationError("Task start date must not be after its deadline")
    if start_date < project.start_date:
        raise TaskValidationError("Task cannot start before its project")
    if deadline >= project.deadline:
        raise TaskValidationError(
            "Task deadline must be before its project deadline"
        )


async def _validate_project_employees(
    session: AsyncSession,
    project_id: int,
    employee_ids: list[int],
) -> None:
    active_member_ids = await task_crud.get_active_project_member_ids(
        session,
        project_id,
        set(employee_ids),
    )
    if active_member_ids != set(employee_ids):
        raise TaskValidationError(
            "All assigned employees must be active members of the project"
        )


async def create_task(
    session: AsyncSession,
    project_id: int,
    payload: TaskCreateRequest,
) -> tuple[Task, list[int]]:
    project = await project_crud.get_project(session, project_id)
    if project is None:
        raise TaskProjectNotFoundError("Project not found")

    _validate_task_dates(project, payload.start_date, payload.deadline)
    await _validate_project_employees(session, project_id, payload.employee_ids)

    task = task_crud.create_task(
        session,
        project_id=project_id,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        start_date=payload.start_date,
        deadline=payload.deadline,
        estimated_hours=payload.estimated_hours,
    )
    try:
        await session.flush()
        task_crud.replace_task_employee_assignments(
            session,
            task,
            payload.employee_ids,
        )
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError(
            "Task could not be created because its data conflicts with the database"
        ) from error

    return task, sorted(payload.employee_ids)


async def list_project_tasks(
    session: AsyncSession,
    project_id: int,
    *,
    limit: int,
    offset: int,
) -> list[tuple[Task, list[int]]]:
    if await project_crud.get_project(session, project_id) is None:
        raise TaskProjectNotFoundError("Project not found")

    tasks = await task_crud.list_project_tasks(
        session,
        project_id,
        limit=limit,
        offset=offset,
    )
    employees_by_task = await task_crud.list_task_employee_ids(
        session,
        {task.task_id for task in tasks},
    )
    return [
        (task, employees_by_task.get(task.task_id, []))
        for task in tasks
    ]


async def get_task(
    session: AsyncSession,
    task_id: int,
) -> tuple[Task, list[int]]:
    task = await task_crud.get_task(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")
    employees_by_task = await task_crud.list_task_employee_ids(session, {task_id})
    return task, employees_by_task.get(task_id, [])


async def update_task(
    session: AsyncSession,
    task_id: int,
    payload: TaskUpdateRequest,
) -> tuple[Task, list[int]]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise TaskValidationError("At least one task field must be provided")
    if any(
        value is None
        for field, value in changes.items()
        if field != "description"
    ):
        raise TaskValidationError("Only description can be null")

    task = await task_crud.get_task_for_update(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")
    project = await project_crud.get_project(session, task.project_id)
    if project is None:
        raise TaskProjectNotFoundError("Project not found")

    employee_ids = changes.pop("employee_ids", None)
    if employee_ids is not None:
        await _validate_project_employees(session, task.project_id, employee_ids)

    effective_start_date = (
        payload.start_date if payload.start_date is not None else task.start_date
    )
    effective_deadline = (
        payload.deadline if payload.deadline is not None else task.deadline
    )
    _validate_task_dates(project, effective_start_date, effective_deadline)

    task_crud.update_task(task, changes)
    if employee_ids is not None:
        await task_crud.remove_task_employee_assignments(session, task)
        task_crud.replace_task_employee_assignments(session, task, employee_ids)

    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError(
            "Task could not be updated because its data conflicts with the database"
        ) from error

    employees_by_task = await task_crud.list_task_employee_ids(session, {task_id})
    return task, employees_by_task.get(task_id, [])


async def delete_task(session: AsyncSession, task_id: int) -> None:
    task = await task_crud.get_task_for_update(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")
    if await task_crud.task_has_time_logs(session, task_id):
        raise TaskConflictError("Tasks with logged work cannot be deleted")
    if await task_crud.task_has_child_tasks(session, task_id):
        raise TaskConflictError("Tasks with subtasks cannot be deleted")

    await session.delete(task)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError(
            "Task could not be deleted because it is still in use"
        ) from error
