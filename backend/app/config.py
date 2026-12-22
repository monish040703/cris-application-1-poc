"""Validated development settings. Never print settings errors with raw inputs."""

import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def validate_database_url(value: str) -> str:
    """Accept explicit PostgreSQL/Psycopg targets; remote targets require verified TLS."""
    try:
        url = make_url(value)
        valid = (
            url.drivername == "postgresql+psycopg"
            and bool(url.host)
            and bool(url.database)
            and bool(url.username)
            and not set(url.query).intersection(
                {"host", "hostaddr", "port", "dbname", "user", "password", "service", "servicefile"}
            )
            and (
                url.host in {"localhost", "127.0.0.1", "::1"}
                or url.query.get("sslmode") == "verify-full"
            )
        )
        # Accessing port validates its numeric representation as well.
        _ = url.port
    except (ArgumentError, ValueError):
        valid = False
    if not valid:
        raise ValueError(
            "Use an explicit PostgreSQL/Psycopg URL; remote hosts require verify-full TLS"
        )
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    database_url: SecretStr
    cors_origins: list[str] = Field(default_factory=list)
    # Optional for health-only foundation; authentication fails closed until configured.
    public_app_origin: str | None = None
    auth_throttle_hmac_key: SecretStr | None = None
    audit_retention_days: int = Field(default=90, ge=1, le=3650)
    private_cad_enabled: bool = False
    cad_storage_backend: Literal["local", "windows-smb"] = "local"
    windows_smb_root: str | None = None
    private_storage_dir: Path = ENV_FILE.parents[1] / ".local" / "private-drawings"
    drawing_max_bytes: int = Field(default=20 * 1024 * 1024, ge=1, le=100 * 1024 * 1024)
    smtp_host: str | None = None
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    mail_from: str | None = None

    @model_validator(mode="after")
    def production_boundary(self):
        if self.cad_storage_backend == "windows-smb":
            from app.workflow.windows_storage import unc_root

            unc_root(self.windows_smb_root)
        if self.app_env == "production":
            url = make_url(self.database_url.get_secret_value())
            if (
                (url.host, url.port, url.database, url.username)
                != ("127.0.0.1", 5432, "cris_erp_production", "cris_erp_runtime")
                or url.query
                or url.password is not None
            ):
                raise ValueError("Production requires the dedicated runtime target and passfile")
            if (
                self.public_app_origin != "https://erp.crisgroup.co.in"
                or not self.auth_throttle_hmac_key
            ):
                raise ValueError("Production requires the exact HTTPS origin and authentication")
            if self.private_cad_enabled and self.cad_storage_backend != "windows-smb":
                raise ValueError("The rehearsal CAD adapter is not enabled in production")
        return self

    @field_validator("public_app_origin")
    @classmethod
    def check_public_origin(cls, value):
        if not value:
            return None
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.path
            or url.query
            or url.fragment
        ):
            raise ValueError("PUBLIC_APP_ORIGIN must be an exact HTTPS origin")
        _ = url.port
        return value

    @field_validator("auth_throttle_hmac_key", mode="before")
    @classmethod
    def check_throttle_key(cls, value):
        if value is None or value == "":
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if len(raw) < 32:
            raise ValueError("Use at least 32 characters for the private throttle key")
        return value

    db_pool_size: int = Field(default=5, ge=1, le=20)
    db_pool_timeout: int = Field(default=5, ge=1, le=30)
    db_connect_timeout: int = Field(default=5, ge=1, le=30)
    db_statement_timeout_ms: int = Field(default=5000, ge=1, le=30000)

    @field_validator("database_url")
    @classmethod
    def check_database_url(cls, value: SecretStr) -> SecretStr:
        validate_database_url(value.get_secret_value())
        return value

    @field_validator("cors_origins")
    @classmethod
    def check_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"}
                or not url.hostname
                or url.username
                or url.password
                or url.path
                or url.query
                or url.fragment
            ):
                raise ValueError("CORS origins must be exact HTTP(S) origins without paths")
            _ = url.port
        return origins


def load_settings() -> Settings:
    """Fail safely even when environment parsing errors contain raw secret inputs."""
    try:
        return Settings(_env_file=None) if os.getenv("CRIS_DISABLE_DOTENV") == "1" else Settings()
    except ValidationError as error:
        fields = sorted(
            {
                str(item["loc"][0]).upper() if item["loc"] else "CROSS-FIELD CONSTRAINT"
                for item in error.errors(include_input=False, include_context=False)
            }
        )
        raise RuntimeError("Invalid backend configuration fields: " + ", ".join(fields)) from None
    except (SettingsError, ValueError):
        raise RuntimeError(
            "Invalid backend configuration; check required settings and bounds"
        ) from None
