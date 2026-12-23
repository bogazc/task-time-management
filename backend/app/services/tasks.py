from datetime import date
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import projects as project_crud
from app.crud import subtasks as subtask_crud
from app.crud import tasks as task_crud
from app.crud import technologies as technology_crud
from app.models.projects import Project
from app.models.tasks import Task
from app.schemas.tasks import TaskCreateRequest, TaskStatus, TaskUpdateRequest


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


class TaskPermissionError(TaskServiceError):
    pass


TASK_STATUS_TRANSITIONS: dict[str, str] = {
    "BACKLOG": "TODO",
    "TODO": "IN_PROGRESS",
    "IN_PROGRESS": "REVIEW",
    "REVIEW": "DONE",
}


def validate_task_status_transition(
    current_status: str,
    new_status: TaskStatus,
) -> None:
    if new_status == current_status:
        return
    if TASK_STATUS_TRANSITIONS.get(current_status) != new_status:
        raise TaskConflictError(
            f"Task status cannot transition from {current_status} to {new_status}"
        )


def validate_task_dates(
    project: Project,
    start_date: date,
    deadline: date,
) -> None:
    if start_date > deadline:
        raise TaskValidationError("Task start date must not be after its deadline")
    if start_date < project.start_date:
        raise TaskValidationError("Task cannot start before its project")
    if deadline > project.deadline:
        raise TaskValidationError(
            "Task deadline cannot be after its project deadline"
        )


def validate_subtask_against_parent(
    parent: Task,
    start_date: date,
    deadline: date,
    estimated_hours: Decimal,
    status: str,
) -> None:
    if start_date < parent.start_date or deadline > parent.deadline:
        raise TaskValidationError(
            "Subtask dates must be within its parent task dates"
        )
    if estimated_hours > parent.estimated_hours:
        raise TaskValidationError(
            "Subtask estimate cannot exceed its parent task estimate"
        )
    if parent.status == "DONE" and status != "DONE":
        raise TaskConflictError(
            "A completed parent task cannot have an unfinished subtask"
        )


async def validate_project_employees(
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


async def validate_required_technology(
    session: AsyncSession,
    technology_id: int | None,
) -> None:
    if technology_id is None:
        return
    technologies = await technology_crud.get_technologies_by_ids(
        session,
        {technology_id},
    )
    if not technologies:
        raise TaskValidationError("Required technology does not exist")


async def create_task(
    session: AsyncSession,
    project_id: int,
    payload: TaskCreateRequest,
    *,
    parent_task_id: int | None = None,
) -> tuple[Task, list[int]]:
    project = await project_crud.get_project(session, project_id)
    if project is None:
        raise TaskProjectNotFoundError("Project not found")
    validate_task_dates(project, payload.start_date, payload.deadline)
    await validate_required_technology(
        session,
        payload.required_technology_id,
    )
    await validate_project_employees(session, project_id, payload.employee_ids)

    task = task_crud.create_task(
        session,
        project_id=project_id,
        parent_task_id=parent_task_id,
        required_technology_id=payload.required_technology_id,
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


async def list_employee_assigned_tasks(
    session: AsyncSession,
    employee_id: int,
    *,
    limit: int,
    offset: int,
) -> list[tuple[Task, list[int]]]:
    tasks = await task_crud.list_employee_assigned_tasks(
        session,
        employee_id,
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


async def list_available_employee_tasks(
    session: AsyncSession,
    employee_id: int,
    *,
    limit: int,
    offset: int,
) -> list[tuple[Task, list[int]]]:
    tasks = await task_crud.list_available_tasks(
        session,
        employee_id,
        limit=limit,
        offset=offset,
    )
    return [(task, []) for task in tasks]


async def claim_employee_task(
    session: AsyncSession,
    task_id: int,
    employee_id: int,
) -> tuple[Task, list[int]]:
    task = await task_crud.get_task_for_update(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")
    if task.status == "DONE":
        raise TaskConflictError("Completed tasks cannot be claimed")
    if employee_id not in await task_crud.get_active_project_member_ids(
        session,
        task.project_id,
        {employee_id},
    ):
        raise TaskPermissionError(
            "You must be an active member of the task's project to claim it"
        )
    if await task_crud.list_task_employee_ids(session, {task_id}):
        raise TaskConflictError("Task has already been assigned")

    task_crud.replace_task_employee_assignments(session, task, [employee_id])
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError("Task could not be claimed") from error
    return task, [employee_id]


async def update_employee_task_status(
    session: AsyncSession,
    task_id: int,
    employee_id: int,
    new_status: TaskStatus,
) -> tuple[Task, list[int]]:
    task = await task_crud.get_task_for_update(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")

    employees_by_task = await task_crud.list_task_employee_ids(session, {task_id})
    employee_ids = employees_by_task.get(task_id, [])
    if employee_id not in employee_ids:
        raise TaskPermissionError("You can only update tasks assigned to you")

    validate_task_status_transition(task.status, new_status)
    if new_status == "DONE" and await subtask_crud.task_has_incomplete_subtasks(
        session,
        task_id,
    ):
        raise TaskConflictError(
            "Task cannot be completed while it has unfinished subtasks"
        )

    task.status = new_status
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError("Task status could not be updated") from error
    return task, employee_ids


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
        if field not in {"description", "required_technology_id"}
    ):
        raise TaskValidationError(
            "Only description and required technology can be null"
        )

    task = await task_crud.get_task_for_update(session, task_id)
    if task is None:
        raise TaskNotFoundError("Task not found")
    project = await project_crud.get_project(session, task.project_id)
    if project is None:
        raise TaskProjectNotFoundError("Project not found")
    parent = None
    if task.parent_task_id is not None:
        parent = await task_crud.get_task_for_update(
            session,
            task.parent_task_id,
        )
        if parent is None:
            raise TaskConflictError("Parent task no longer exists")

    employee_ids = changes.pop("employee_ids", None)
    if employee_ids is not None:
        await validate_project_employees(session, task.project_id, employee_ids)
    if "required_technology_id" in changes:
        await validate_required_technology(
            session,
            changes["required_technology_id"],
        )

    effective_start_date = (
        payload.start_date if payload.start_date is not None else task.start_date
    )
    effective_deadline = (
        payload.deadline if payload.deadline is not None else task.deadline
    )
    effective_estimated_hours = (
        payload.estimated_hours
        if payload.estimated_hours is not None
        else task.estimated_hours
    )
    effective_status = payload.status if payload.status is not None else task.status
    if payload.status is not None:
        validate_task_status_transition(task.status, payload.status)
    validate_task_dates(project, effective_start_date, effective_deadline)
    if parent is not None:
        validate_subtask_against_parent(
            parent,
            effective_start_date,
            effective_deadline,
            effective_estimated_hours,
            effective_status,
        )
        parent_subtask_estimate = (
            await subtask_crud.get_task_subtask_estimated_hours(
                session,
                parent.task_id,
            )
        )
        if (
            parent_subtask_estimate
            - task.estimated_hours
            + effective_estimated_hours
            > parent.estimated_hours
        ):
            raise TaskValidationError(
                "Direct subtask estimates cannot exceed the parent task estimate"
            )

    if await subtask_crud.task_has_subtask_outside_date_range(
        session,
        task_id,
        effective_start_date,
        effective_deadline,
    ):
        raise TaskConflictError("Task dates cannot exclude existing subtasks")
    if (
        await subtask_crud.get_task_subtask_estimated_hours(session, task_id)
        > effective_estimated_hours
    ):
        raise TaskValidationError(
            "Task estimate cannot be lower than the sum of its direct subtasks"
        )
    if effective_status == "DONE" and await subtask_crud.task_has_incomplete_subtasks(
        session,
        task_id,
    ):
        raise TaskConflictError(
            "Task cannot be completed while it has unfinished subtasks"
        )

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
    if await subtask_crud.task_has_child_tasks(session, task_id):
        raise TaskConflictError("Tasks with subtasks cannot be deleted")

    await session.delete(task)
    try:
        await session.commit()
    except IntegrityError as error:
        await session.rollback()
        raise TaskConflictError(
            "Task could not be deleted because it is still in use"
        ) from error
