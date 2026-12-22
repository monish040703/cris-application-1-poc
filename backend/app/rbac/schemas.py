"""Separate profile, membership and permission contracts prevent mass assignment."""

from uuid import UUID

from pydantic import Field, SecretStr, field_validator

from app.auth.schemas import EmailRequest, StrictRequest, normalize_new_username


class CreateUser(StrictRequest):
    username: str
    email: str | None = None
    active: bool = True

    @field_validator("username")
    @classmethod
    def clean_username(cls, value):
        return normalize_new_username(value)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value):
        return EmailRequest(email=value).email if value is not None else None

    display_name: str = Field(min_length=1, max_length=100)

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value):
        if not value.strip():
            raise ValueError("Display name is required")
        return value.strip()

    initial_password: SecretStr = Field(min_length=12, max_length=128)
    role_ids: list[UUID] = Field(min_length=1, max_length=30)


class AdminPasswordReset(StrictRequest):
    expected_version: int = Field(ge=1)
    temporary_password: SecretStr = Field(min_length=12, max_length=128)


class EditUser(StrictRequest):
    expected_version: int = Field(ge=1)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    active: bool | None = None

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Display name is required")
        return value.strip() if value else value


class MembershipRequest(StrictRequest):
    expected_version: int = Field(ge=1)
    role_ids: list[UUID] = Field(min_length=1, max_length=30)


class RoleNameRequest(StrictRequest):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Role name is required")
        return value.strip()


class CreateRole(RoleNameRequest):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,49}$")
    name: str = Field(min_length=1, max_length=100)


class EditRole(RoleNameRequest):
    expected_version: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)
    active: bool


class PermissionRequest(StrictRequest):
    expected_version: int = Field(ge=1)
    codes: list[str] = Field(max_length=100)


class FinanceGrantRequest(StrictRequest):
    permission_code: str = Field(max_length=100)


class OverrideRequest(StrictRequest):
    expected_version: int = Field(ge=1)
    allowed: bool | None
