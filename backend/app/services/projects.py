from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import tasks as task_crud


class ProjectMemberCannotBeRemovedError(Exception):
    pass


async def ensure_project_member_can_be_removed(
    session: AsyncSession,
    project_id: int,
    employee_id: int,
) -> None:
    has_unfinished_tasks = await task_crud.employee_has_unfinished_tasks(
        session,
        project_id,
        employee_id,
    )
    if has_unfinished_tasks:
        raise ProjectMemberCannotBeRemovedError(
            "Project members assigned to unfinished tasks cannot be removed"
        )
