from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel

ProjectComplexity = Literal["LOW", "MEDIUM", "HIGH", "ENTERPRISE"]
ProjectStatus = Literal["PLANNING", "IN_PROGRESS", "ON_HOLD", "COMPLETED"]
ProjectRole = Literal[
    "TECH_LEAD",
    "BACKEND_DEV",
    "FRONTEND_DEV",
    "QA_TESTER",
    "ANALYST",
]


class ProjectCreateRequest(RequestModel):
    client_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    manager_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    complexity_level: ProjectComplexity
    estimated_hours: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=8,
        decimal_places=2,
    )
    start_date: date = Field(default_factory=date.today)
    deadline: date
    status: ProjectStatus = "PLANNING"

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Project name must not be empty")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("deadline")
    @classmethod
    def reject_past_deadline(cls, value: date) -> date:
        if value < date.today():
            raise ValueError("Deadline cannot be in the past")
        return value

    @model_validator(mode="after")
    def validate_project_dates(self) -> "ProjectCreateRequest":
        if self.start_date > self.deadline:
            raise ValueError("Project start date must not be after its deadline")
        return self


class ProjectUpdateRequest(RequestModel):
    client_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    manager_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=10000)
    complexity_level: ProjectComplexity | None = None
    estimated_hours: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=8,
        decimal_places=2,
    )
    start_date: date | None = None
    deadline: date | None = None
    status: ProjectStatus | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Project name must not be empty")
        return value

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("deadline")
    @classmethod
    def reject_past_deadline(cls, value: date | None) -> date | None:
        if value is not None and value < date.today():
            raise ValueError("Deadline cannot be in the past")
        return value


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: int
    client_id: int
    manager_id: int
    name: str
    description: str | None
    complexity_level: ProjectComplexity
    estimated_hours: Decimal | None
    start_date: date
    deadline: date
    status: ProjectStatus


class ProjectMemberCreateRequest(RequestModel):
    employee_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    project_role: ProjectRole
    allocation_percentage: int = Field(ge=1, le=100)


class ProjectMemberUpdateRequest(RequestModel):
    project_role: ProjectRole | None = None
    allocation_percentage: int | None = Field(default=None, ge=1, le=100)


class ProjectEmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    first_name: str
    last_name: str


class ProjectMemberResponse(BaseModel):
    project_id: int
    employee_id: int
    employee: ProjectEmployeeResponse
    project_role: ProjectRole
    allocation_percentage: int


class ProjectTechnologyCreateRequest(RequestModel):
    technology_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    architect_notes: str | None = Field(default=None, max_length=10000)
    reference_url: str | None = Field(default=None, max_length=500)

    @field_validator("architect_notes", "reference_url")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ProjectTechnologyUpdateRequest(RequestModel):
    architect_notes: str | None = Field(default=None, max_length=10000)
    reference_url: str | None = Field(default=None, max_length=500)

    @field_validator("architect_notes", "reference_url")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ProjectTechnologyReferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    technology_id: int
    name: str
    category: str


class ProjectTechnologyResponse(BaseModel):
    project_id: int
    technology_id: int
    technology: ProjectTechnologyReferenceResponse
    architect_notes: str | None
    reference_url: str | None = None
