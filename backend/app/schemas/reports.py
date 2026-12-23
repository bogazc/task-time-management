from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class TaskHoursReport(BaseModel):
    task_id: int
    title: str
    estimated_hours: Decimal
    actual_hours: Decimal
    labor_cost: Decimal


class ProjectReportResponse(BaseModel):
    project_id: int
    project_name: str
    project_estimated_hours: Decimal | None
    task_estimated_hours: Decimal
    actual_hours: Decimal
    labor_cost: Decimal
    tasks: list[TaskHoursReport]


class EmployeeWorkloadReport(BaseModel):
    employee_id: int
    first_name: str
    last_name: str
    current_allocation_percentage: int
    period_start: date
    period_end: date
    actual_hours: Decimal
    labor_cost: Decimal
