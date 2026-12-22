from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
)


class EmployeeTaskScheduleEntryResponse(BaseModel):
    entry_type: Literal["TASK"]
    task_id: int
    project_id: int
    employee_id: int
    title: str
    start_date: date
    deadline: date


class EmployeeMeetingScheduleEntryResponse(BaseModel):
    entry_type: Literal["MEETING"]
    meeting_id: int
    employee_id: int
    title: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime


EmployeeScheduleEntryResponse = Annotated[
    EmployeeTaskScheduleEntryResponse | EmployeeMeetingScheduleEntryResponse,
    Field(discriminator="entry_type"),
]
