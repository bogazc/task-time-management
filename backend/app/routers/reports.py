from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_POSTGRES_INTEGER
from app.db.database import get_db
from app.models.employees import Employee
from app.routers.auth import get_current_employee, require_admin_or_pm
from app.schemas.reports import EmployeeWorkloadReport, ProjectReportResponse
from app.services import reports as report_service
from app.services.reports import (
    ReportNotFoundError,
    ReportServiceError,
    ReportValidationError,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _to_http_error(error: ReportServiceError) -> HTTPException:
    if isinstance(error, ReportNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        )
    if isinstance(error, ReportValidationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        )
    raise error


@router.get("/me", response_model=EmployeeWorkloadReport)
async def get_my_report(
    period_start: date = Query(alias="from"),
    period_end: date = Query(alias="to"),
    employee: Employee = Depends(get_current_employee),
    session: AsyncSession = Depends(get_db),
) -> EmployeeWorkloadReport:
    try:
        return await report_service.get_employee_report(
            session,
            employee.employee_id,
            period_start,
            period_end,
        )
    except ReportServiceError as error:
        raise _to_http_error(error) from error


@router.get(
    "/projects/{project_id}",
    response_model=ProjectReportResponse,
)
async def get_project_report(
    project_id: int = Path(ge=1, le=MAX_POSTGRES_INTEGER),
    period_start: date | None = Query(default=None, alias="from"),
    period_end: date | None = Query(default=None, alias="to"),
    employee: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> ProjectReportResponse:
    try:
        return await report_service.get_project_report(
            session,
            project_id,
            manager_id=(
                employee.employee_id
                if employee.system_role == "PM"
                else None
            ),
            period_start=period_start,
            period_end=period_end,
        )
    except ReportServiceError as error:
        raise _to_http_error(error) from error


@router.get("/workload", response_model=list[EmployeeWorkloadReport])
async def list_workload_report(
    period_start: date = Query(alias="from"),
    period_end: date = Query(alias="to"),
    project_id: int | None = Query(
        default=None,
        ge=1,
        le=MAX_POSTGRES_INTEGER,
    ),
    employee: Employee = Depends(require_admin_or_pm),
    session: AsyncSession = Depends(get_db),
) -> list[EmployeeWorkloadReport]:
    try:
        return await report_service.list_employee_workload(
            session,
            period_start,
            period_end,
            project_id=project_id,
            manager_id=(
                employee.employee_id
                if employee.system_role == "PM"
                else None
            ),
        )
    except ReportServiceError as error:
        raise _to_http_error(error) from error
