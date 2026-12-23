from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import AwareDatetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import WORKER_ROLES, get_current_employee
from app.schemas.scheduling import (
    EmployeeMeetingScheduleEntryResponse,
    EmployeeScheduleEntryResponse,
    EmployeeTaskScheduleEntryResponse,
)
from app.services import scheduling as scheduling_service
from app.services.scheduling import (
    SchedulingNotFoundError,
    SchedulingServiceError,
    SchedulingValidationError,
)

router = APIRouter(tags=["scheduling"])


def _to_http_error(error: SchedulingServiceError) -> HTTPException:
    if isinstance(error, SchedulingNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, SchedulingValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    raise error


@router.get(
    "/employees/{employee_id}/schedule",
    response_model=list[EmployeeScheduleEntryResponse],
)
async def list_employee_schedule(
    employee_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    starts_at: AwareDatetime = Query(alias="from"),
    ends_at: AwareDatetime = Query(alias="to"),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeScheduleEntryResponse]:
    if employee.system_role not in WORKER_ROLES | {"ADMIN", "PM"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee schedule access is not permitted",
        )
    if (
        employee.system_role in WORKER_ROLES
        and employee.employee_id != employee_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employees can only access their own schedule",
        )

    try:
        task_entries, meeting_entries = await scheduling_service.list_employee_schedule(
            session,
            employee_id,
            starts_at,
            ends_at,
        )
    except SchedulingServiceError as error:
        raise _to_http_error(error) from error

    entries: list[
        tuple[datetime, str, int, EmployeeScheduleEntryResponse]
    ] = []
    entries.extend(
        (
            datetime.combine(
                task.start_date,
                time.min,
                tzinfo=scheduling_service.CALENDAR_TIMEZONE,
            ).astimezone(timezone.utc),
            "TASK",
            task.task_id,
            EmployeeTaskScheduleEntryResponse(
                entry_type="TASK",
                task_id=task.task_id,
                project_id=task.project_id,
                employee_id=employee_id,
                title=task.title,
                start_date=task.start_date,
                deadline=task.deadline,
            ),
        )
        for task in task_entries
    )
    entries.extend(
        (
            meeting.starts_at,
            "MEETING",
            meeting.meeting_id,
            EmployeeMeetingScheduleEntryResponse(
                entry_type="MEETING",
                meeting_id=meeting.meeting_id,
                employee_id=employee_id,
                title=meeting.title,
                starts_at=meeting.starts_at,
                ends_at=meeting.ends_at,
            ),
        )
        for meeting in meeting_entries
    )
    entries.sort(key=lambda entry: entry[:3])
    return [entry[3] for entry in entries]
