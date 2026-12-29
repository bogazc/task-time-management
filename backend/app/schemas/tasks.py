from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel

TaskStatus = Literal["BACKLOG", "TODO", "IN_PROGRESS", "REVIEW", "DONE"]


class TaskCreateRequest(RequestModel):
    employee_ids: list[int] = Field(default_factory=list, max_length=100)
    required_technology_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    acceptance_criteria: str | None = Field(default=None, max_length=10000)
    status: TaskStatus = "BACKLOG"
    start_date: date
    deadline: date
    estimated_hours: Decimal = Field(
        ge=0,
        max_digits=6,
        decimal_places=2,
    )

    @field_validator("employee_ids")
    @classmethod
    def validate_employee_ids(cls, value: list[int]) -> list[int]:
        if any(
            employee_id <= 0 or employee_id > MAX_POSTGRES_INTEGER
            for employee_id in value
        ):
            raise ValueError(f"IDs must be between 1 and {MAX_POSTGRES_INTEGER}")
        if len(value) != len(set(value)):
            raise ValueError("Employee IDs must not contain duplicates")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Task title must not be empty")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("acceptance_criteria")
    @classmethod
    def strip_acceptance_criteria(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_dates(self) -> "TaskCreateRequest":
        if self.start_date > self.deadline:
            raise ValueError("Task start date must not be after its deadline")
        return self


class TaskUpdateRequest(RequestModel):
    employee_ids: list[int] | None = Field(default=None, max_length=100)
    required_technology_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    acceptance_criteria: str | None = Field(default=None, max_length=10000)
    status: TaskStatus | None = None
    start_date: date | None = None
    deadline: date | None = None
    estimated_hours: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=6,
        decimal_places=2,
    )

    @field_validator("employee_ids")
    @classmethod
    def validate_employee_ids(
        cls,
        value: list[int] | None,
    ) -> list[int] | None:
        if value is None:
            return None
        if any(
            employee_id <= 0 or employee_id > MAX_POSTGRES_INTEGER
            for employee_id in value
        ):
            raise ValueError(f"IDs must be between 1 and {MAX_POSTGRES_INTEGER}")
        if len(value) != len(set(value)):
            raise ValueError("Employee IDs must not contain duplicates")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Task title must not be empty")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("acceptance_criteria")
    @classmethod
    def strip_acceptance_criteria(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TaskStatusUpdateRequest(RequestModel):
    status: TaskStatus


class TaskReviewSubmitRequest(RequestModel):
    comment: str | None = Field(default=None, max_length=10000)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TaskReviewApproveRequest(RequestModel):
    comment: str | None = Field(default=None, max_length=10000)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TaskReviewRejectRequest(RequestModel):
    comment: str = Field(min_length=1, max_length=10000)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Rejection comment must not be empty")
        return value


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: int
    project_id: int
    parent_task_id: int | None
    required_technology_id: int | None
    employee_ids: list[int]
    title: str
    description: str | None
    acceptance_criteria: str | None
    required_technology_guidelines: str | None
    project_technology_architect_notes: str | None = None
    project_technology_reference_url: str | None = None
    status: TaskStatus
    start_date: date
    deadline: date
    estimated_hours: Decimal
    review_requested_at: datetime | None = None
    review_requested_by_id: int | None = None
    reviewed_at: datetime | None = None
    reviewed_by_id: int | None = None
    review_notes: str | None = None
