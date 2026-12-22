from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel


def _validate_employee_ids(employee_ids: list[int]) -> list[int]:
    if any(
        employee_id <= 0 or employee_id > MAX_POSTGRES_INTEGER
        for employee_id in employee_ids
    ):
        raise ValueError(f"IDs must be between 1 and {MAX_POSTGRES_INTEGER}")
    if len(employee_ids) != len(set(employee_ids)):
        raise ValueError("Employee IDs must not contain duplicates")
    return employee_ids


class ScheduledMeetingCreateRequest(RequestModel):
    title: str = Field(min_length=1, max_length=200)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    employee_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Meeting title must not be empty")
        return value

    @field_validator("employee_ids")
    @classmethod
    def validate_participants(cls, value: list[int]) -> list[int]:
        return _validate_employee_ids(value)

    @model_validator(mode="after")
    def validate_interval(self) -> "ScheduledMeetingCreateRequest":
        if self.starts_at >= self.ends_at:
            raise ValueError("Meeting start must be before its end")
        return self


class ScheduledMeetingUpdateRequest(RequestModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    employee_ids: list[int] | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Meeting title must not be empty")
        return value

    @field_validator("employee_ids")
    @classmethod
    def validate_participants(
        cls,
        value: list[int] | None,
    ) -> list[int] | None:
        if value is None:
            return None
        return _validate_employee_ids(value)

    @model_validator(mode="after")
    def validate_update(self) -> "ScheduledMeetingUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one meeting field must be provided")
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.starts_at >= self.ends_at
        ):
            raise ValueError("Meeting start must be before its end")
        return self


class ScheduledMeetingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    meeting_id: int
    title: str
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    employee_ids: list[int]
