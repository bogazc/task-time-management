from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel


class TaskScheduleBlockCreateRequest(RequestModel):
    employee_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def validate_interval(self) -> "TaskScheduleBlockCreateRequest":
        if self.starts_at >= self.ends_at:
            raise ValueError("Schedule start must be before its end")
        return self


class TaskScheduleBlockUpdateRequest(RequestModel):
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> "TaskScheduleBlockUpdateRequest":
        if self.starts_at is None and self.ends_at is None:
            raise ValueError("At least one schedule timestamp must be provided")
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.starts_at >= self.ends_at
        ):
            raise ValueError("Schedule start must be before its end")
        return self


class TaskScheduleBlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    schedule_block_id: int
    task_id: int
    project_id: int
    employee_id: int
    starts_at: AwareDatetime
    ends_at: AwareDatetime


class EmployeeTaskScheduleEntryResponse(BaseModel):
    entry_type: Literal["TASK"]
    schedule_block_id: int
    task_id: int
    project_id: int
    employee_id: int
    title: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime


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
