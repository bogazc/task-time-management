from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel


class TimeLogCreateRequest(RequestModel):
    task_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    work_date: date
    hours_spent: Decimal = Field(
        gt=0,
        le=24,
        max_digits=5,
        decimal_places=2,
    )
    work_description: str = Field(min_length=1, max_length=10000)

    @field_validator("work_description")
    @classmethod
    def strip_work_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Work description must not be empty")
        return value


class TimeLogUpdateRequest(RequestModel):
    work_date: date | None = None
    hours_spent: Decimal | None = Field(
        default=None,
        gt=0,
        le=24,
        max_digits=5,
        decimal_places=2,
    )
    work_description: str | None = Field(
        default=None,
        min_length=1,
        max_length=10000,
    )

    @field_validator("work_description")
    @classmethod
    def strip_work_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Work description must not be empty")
        return value

    @model_validator(mode="after")
    def validate_update(self) -> "TimeLogUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one time log field must be provided")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Time log fields cannot be null")
        return self


class TimeLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time_log_id: int
    task_id: int
    employee_id: int
    work_date: date
    hours_spent: Decimal
    work_description: str
