"""Validate account inputs and expose public account fields."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator

NewPassword = Annotated[SecretStr, Field(min_length=15, max_length=128)]


class EmailInput(BaseModel):
    email: Annotated[str, Field(max_length=320)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        try:
            valid = validate_email(value.strip(), allow_smtputf8=False, check_deliverability=False)
        except EmailNotValidError:
            raise ValueError("Enter a valid email address") from None
        return valid.ascii_email.lower()


class RegistrationInput(EmailInput):
    password: NewPassword


class Message(BaseModel):
    detail: str


class LoginInput(EmailInput):
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str | None
    units: Literal["imperial", "metric"]
    email_verified_at: datetime | None


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None
    units: Literal["imperial", "metric"] = "imperial"


class TokenInput(BaseModel):
    token: Annotated[SecretStr, Field(min_length=43, max_length=43)]


class PasswordResetInput(TokenInput):
    password: NewPassword
