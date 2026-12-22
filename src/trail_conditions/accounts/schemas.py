"""Validate account inputs and expose public account fields."""

from typing import Annotated

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, Field, SecretStr, field_validator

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
