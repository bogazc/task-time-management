from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud import projects as project_crud
from app.crud import reports as report_crud
from app.schemas.reports import (
    EmployeeWorkloadReport,
    ProjectReportResponse,
    TaskHoursReport,
)


class ReportServiceError(Exception):
    pass


class ReportNotFoundError(ReportServiceError):
    pass


class ReportValidationError(ReportServiceError):
    pass


def _validate_period(period_start: date, period_end: date) -> None:
    if period_start > period_end:
        raise ReportValidationError("Report start date must not be after its end")


async def get_project_report(
    session: AsyncSession,
    project_id: int,
    *,
    manager_id: int | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
) -> ProjectReportResponse:
    if period_start is not None and period_end is not None:
        _validate_period(period_start, period_end)

    project = await project_crud.get_project(session, project_id)
    if project is None or (
        manager_id is not None and project.manager_id != manager_id
    ):
        raise ReportNotFoundError("Project not found")

    rows = await report_crud.get_project_task_report_rows(
        session,
        project_id,
        period_start=period_start,
        period_end=period_end,
    )
    tasks = [
        TaskHoursReport(
            task_id=task_id,
            title=title,
            estimated_hours=estimated_hours,
            actual_hours=actual_hours,
            labor_cost=labor_cost,
        )
        for (
            task_id,
            title,
            estimated_hours,
            actual_hours,
            labor_cost,
        ) in rows
    ]
    return ProjectReportResponse(
        project_id=project.project_id,
        project_name=project.name,
        project_estimated_hours=project.estimated_hours,
        task_estimated_hours=sum(
            (task.estimated_hours for task in tasks),
            Decimal("0.00"),
        ),
        actual_hours=sum(
            (task.actual_hours for task in tasks),
            Decimal("0.00"),
        ),
        labor_cost=sum(
            (task.labor_cost for task in tasks),
            Decimal("0.00"),
        ),
        tasks=tasks,
    )


async def list_employee_workload(
    session: AsyncSession,
    period_start: date,
    period_end: date,
    *,
    project_id: int | None = None,
    manager_id: int | None = None,
) -> list[EmployeeWorkloadReport]:
    _validate_period(period_start, period_end)
    if manager_id is not None and project_id is None:
        raise ReportValidationError(
            "Project ID is required for project manager workload reports"
        )
    if project_id is not None:
        project = await project_crud.get_project(session, project_id)
        if project is None or (
            manager_id is not None and project.manager_id != manager_id
        ):
            raise ReportNotFoundError("Project not found")
    employee_rows, allocations, actuals = (
        await report_crud.list_employee_workload_components(
            session,
            period_start,
            period_end,
            project_id=project_id,
        )
    )
    if project_id is not None:
        involved_employee_ids = set(allocations) | set(actuals)
        employee_rows = [
            row for row in employee_rows if row[0] in involved_employee_ids
        ]
    return [
        EmployeeWorkloadReport(
            employee_id=employee_id,
            first_name=first_name,
            last_name=last_name,
            current_allocation_percentage=allocations.get(employee_id, 0),
            period_start=period_start,
            period_end=period_end,
            actual_hours=actuals.get(
                employee_id,
                (Decimal("0.00"), Decimal("0.00")),
            )[0],
            labor_cost=actuals.get(
                employee_id,
                (Decimal("0.00"), Decimal("0.00")),
            )[1],
        )
        for employee_id, first_name, last_name in employee_rows
    ]


async def get_employee_report(
    session: AsyncSession,
    employee_id: int,
    period_start: date,
    period_end: date,
) -> EmployeeWorkloadReport:
    _validate_period(period_start, period_end)
    employee_rows, allocations, actuals = (
        await report_crud.list_employee_workload_components(
            session,
            period_start,
            period_end,
        )
    )
    employee = next(
        (row for row in employee_rows if row[0] == employee_id),
        None,
    )
    if employee is None:
        raise ReportNotFoundError("Employee not found")

    actual_hours, labor_cost = actuals.get(
        employee_id,
        (Decimal("0.00"), Decimal("0.00")),
    )
    return EmployeeWorkloadReport(
        employee_id=employee_id,
        first_name=employee[1],
        last_name=employee[2],
        current_allocation_percentage=allocations.get(employee_id, 0),
        period_start=period_start,
        period_end=period_end,
        actual_hours=actual_hours,
        labor_cost=labor_cost,
    )
