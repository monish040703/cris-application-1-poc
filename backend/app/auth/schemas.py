"""Strict requests: never trust role fields in identity or login payloads."""

import re
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class EmailRequest(StrictRequest):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        if value.count("@") != 1 or any(c.isspace() for c in value):
            raise ValueError("Enter a valid email address")
        local, domain = value.split("@")
        if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("Enter a valid email address")
        return value


def normalize_username(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{2,63}", value):
        raise ValueError("Use 3–64 letters, digits, periods, underscores or hyphens")
    return value.lower()


def normalize_new_username(value: str) -> str:
    value = normalize_username(value)
    if value.startswith("legacy-"):
        raise ValueError("This username prefix is reserved")
    return value


class LoginRequest(StrictRequest):
    username: str | None = None
    email: str | None = None

    @model_validator(mode="after")
    def normalize_login(self):
        if (self.email is None) == (self.username is None):
            raise ValueError("Enter one sign-in identifier")
        if self.email is not None:
            self.email = EmailRequest(email=self.email).email
        if self.username is not None:
            self.username = normalize_username(self.username)
        return self

    password: SecretStr = Field(min_length=1, max_length=128)


class PasswordRequest(StrictRequest):
    password: SecretStr = Field(min_length=1, max_length=128)


class ChangePasswordRequest(PasswordRequest):
    new_password: SecretStr = Field(min_length=12, max_length=128)


class ResetRequest(StrictRequest):
    token: SecretStr = Field(min_length=43, max_length=100)
    new_password: SecretStr = Field(min_length=12, max_length=128)


class UserView(BaseModel):
    id: UUID
    username: str | None = None
    email: str | None
    display_name: str
    active: bool
    must_change_password: bool
    version: int
    roles: list[str]
    permissions: list[str]
