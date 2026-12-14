from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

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
    client_ids: list[int] = Field(min_length=1, max_length=100)
    participant_employee_ids: list[int] = Field(default_factory=list, max_length=100)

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
    interaction_type: InteractionType
    notes: str
    interaction_date: datetime
    clients: list[ClientReferenceResponse]
    participants: list[EmployeeReferenceResponse]
