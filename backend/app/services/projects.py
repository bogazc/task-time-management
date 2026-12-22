from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import scheduling as scheduling_crud
from app.crud import tasks as task_crud


class ProjectMemberCannotBeRemovedError(Exception):
    pass


async def ensure_project_member_can_be_removed(
    session: AsyncSession,
    project_id: int,
    employee_id: int,
) -> None:
    await scheduling_crud.lock_employees_for_schedule(
        session,
        {employee_id},
    )
    has_unfinished_tasks = await task_crud.employee_has_unfinished_tasks(
        session,
        project_id,
        employee_id,
    )
    has_schedule_blocks = await scheduling_crud.employee_has_task_schedule_blocks(
        session,
        project_id,
        employee_id,
    )
    if has_unfinished_tasks or has_schedule_blocks:
        raise ProjectMemberCannotBeRemovedError(
            "Project members assigned to unfinished tasks or scheduled task blocks cannot be removed"
        )
