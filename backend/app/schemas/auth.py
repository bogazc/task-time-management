from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel


SystemRole = Literal["ADMIN", "PM", "DEVELOPER", "ANALYST", "TESTER"]


class EmailPasswordRequest(RequestModel):
    email: EmailStr = Field(max_length=100)
    password: SecretStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class LoginRequest(EmailPasswordRequest):
    pass


class EmployeeSkillAssignmentRequest(RequestModel):
    technology_id: int = Field(gt=0, le=MAX_POSTGRES_INTEGER)
    proficiency_level: int = Field(ge=1, le=5)


class RegisterEmployeeRequest(EmailPasswordRequest):
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    system_role: SystemRole
    hourly_rate: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    skills: list[EmployeeSkillAssignmentRequest] = Field(default_factory=list, max_length=24)

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if not 12 <= len(password) <= 128:
            raise ValueError("Password must contain between 12 and 128 characters")
        return value

    @field_validator("skills")
    @classmethod
    def validate_unique_skills(
        cls,
        value: list[EmployeeSkillAssignmentRequest],
    ) -> list[EmployeeSkillAssignmentRequest]:
        technology_ids = [skill.technology_id for skill in value]
        if len(technology_ids) != len(set(technology_ids)):
            raise ValueError("Each technology can only be assigned once")
        return value


class EmployeeSkillsUpdateRequest(RequestModel):
    skills: list[EmployeeSkillAssignmentRequest] = Field(max_length=24)

    @field_validator("skills")
    @classmethod
    def validate_unique_skills(
        cls,
        value: list[EmployeeSkillAssignmentRequest],
    ) -> list[EmployeeSkillAssignmentRequest]:
        technology_ids = [skill.technology_id for skill in value]
        if len(technology_ids) != len(set(technology_ids)):
            raise ValueError("Each technology can only be assigned once")
        return value


class EmployeeUpdateRequest(RequestModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = Field(default=None, max_length=100)
    system_role: SystemRole | None = None
    hourly_rate: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty")
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class EmployeeStatusUpdateRequest(RequestModel):
    is_active: bool


class RefreshRequest(RequestModel):
    refresh_token: SecretStr


class ChangePasswordRequest(RequestModel):
    current_password: SecretStr
    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def validate_new_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if not 12 <= len(password) <= 128:
            raise ValueError("Password must contain between 12 and 128 characters")
        return value


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


TechnologyCategory = Literal[
    "BACKEND",
    "FRONTEND",
    "DATABASE",
    "DEVOPS",
    "TESTING",
    "COMMUNICATION",
]


class TechnologyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    technology_id: int
    name: str
    category: TechnologyCategory
    recommendation_guidelines: str | None


class TechnologyCreateRequest(RequestModel):
    name: str = Field(min_length=1, max_length=100)
    category: TechnologyCategory
    recommendation_guidelines: str | None = Field(default=None, max_length=10000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Technology name must not be empty")
        return value

    @field_validator("recommendation_guidelines")
    @classmethod
    def strip_recommendation_guidelines(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TechnologyUpdateRequest(RequestModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category: TechnologyCategory | None = None
    recommendation_guidelines: str | None = Field(default=None, max_length=10000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Technology name must not be empty")
        return value

    @field_validator("recommendation_guidelines")
    @classmethod
    def strip_recommendation_guidelines(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def validate_changes(self) -> "TechnologyUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one technology field must be provided")
        if (
            "name" in self.model_fields_set
            and self.name is None
        ) or (
            "category" in self.model_fields_set
            and self.category is None
        ):
            raise ValueError("Technology name and category cannot be null")
        return self


class EmployeeSkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    technology_id: int
    proficiency_level: int
    technology: TechnologyResponse


class CurrentEmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    first_name: str
    last_name: str
    email: EmailStr
    system_role: SystemRole
    skills: list[EmployeeSkillResponse] = Field(default_factory=list)


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    first_name: str
    last_name: str
    email: EmailStr
    system_role: SystemRole
    hourly_rate: Decimal
    is_active: bool
    skills: list[EmployeeSkillResponse] = Field(default_factory=list)


class EmployeeCompetencySearchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    first_name: str
    last_name: str
    system_role: SystemRole
    skills: list[EmployeeSkillResponse] = Field(default_factory=list)
    current_allocation_percentage: int = 0
    available_allocation_percentage: int = 100
