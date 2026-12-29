from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.constants import MAX_POSTGRES_INTEGER
from app.schemas.base import RequestModel

ClientStatus = Literal["LEAD", "ACTIVE", "INACTIVE"]
InteractionType = Literal["MEETING", "EMAIL", "PHONE", "CHANGE_REQUEST"]


class ClientCreateRequest(RequestModel):
    company_name: str = Field(min_length=1, max_length=150)
    contact_person: str = Field(min_length=1, max_length=100)
    contact_email: EmailStr = Field(max_length=100)
    status: ClientStatus = "LEAD"

    @field_validator("company_name", "contact_person")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Value must not be empty")
        return value

    @field_validator("contact_email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class ClientUpdateRequest(RequestModel):
    company_name: str | None = Field(default=None, min_length=1, max_length=150)
    contact_person: str | None = Field(default=None, min_length=1, max_length=100)
    contact_email: EmailStr | None = Field(default=None, max_length=100)
    status: ClientStatus | None = None

    @field_validator("company_name", "contact_person")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Value must not be empty")
        return value

    @field_validator("contact_email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    client_id: int
    company_name: str
    contact_person: str
    contact_email: EmailStr
    status: ClientStatus


class ClientInteractionCreateRequest(RequestModel):
    interaction_type: InteractionType
    notes: str = Field(min_length=1, max_length=10000)
    interaction_date: datetime | None = None
    project_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    client_ids: list[int] = Field(min_length=1, max_length=100)
    participant_employee_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("interaction_date")
    @classmethod
    def normalize_interaction_date(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    @field_validator("client_ids", "participant_employee_ids")
    @classmethod
    def validate_unique_ids(cls, value: list[int]) -> list[int]:
        if any(
            identifier <= 0 or identifier > MAX_POSTGRES_INTEGER
            for identifier in value
        ):
            raise ValueError(
                f"IDs must be between 1 and {MAX_POSTGRES_INTEGER}"
            )
        if len(value) != len(set(value)):
            raise ValueError("IDs must not contain duplicates")
        return value

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Notes must not be empty")
        return value


class ClientInteractionUpdateRequest(RequestModel):
    interaction_type: InteractionType | None = None
    notes: str | None = Field(default=None, min_length=1, max_length=10000)
    interaction_date: datetime | None = None
    project_id: int | None = Field(
        default=None,
        gt=0,
        le=MAX_POSTGRES_INTEGER,
    )
    client_ids: list[int] | None = Field(default=None, min_length=1, max_length=100)
    participant_employee_ids: list[int] | None = Field(default=None, max_length=100)

    @field_validator("interaction_date")
    @classmethod
    def normalize_interaction_date(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    @field_validator("client_ids", "participant_employee_ids")
    @classmethod
    def validate_unique_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(
            identifier <= 0 or identifier > MAX_POSTGRES_INTEGER
            for identifier in value
        ):
            raise ValueError(
                f"IDs must be between 1 and {MAX_POSTGRES_INTEGER}"
            )
        if len(value) != len(set(value)):
            raise ValueError("IDs must not contain duplicates")
        return value

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Notes must not be empty")
        return value

    @model_validator(mode="after")
    def validate_update(self) -> "ClientInteractionUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one interaction field must be provided")
        for field in self.model_fields_set:
            if field != "project_id" and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ClientReferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    client_id: int
    company_name: str


class EmployeeReferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    first_name: str
    last_name: str


class ClientInteractionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    interaction_id: int
    created_by_employee_id: int
    created_by: EmployeeReferenceResponse
    project_id: int | None
    interaction_type: InteractionType
    notes: str
    interaction_date: datetime
    clients: list[ClientReferenceResponse]
    participants: list[EmployeeReferenceResponse]
