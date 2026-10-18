"""Validated development settings. Never print settings errors with raw inputs."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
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

    app_env: Literal["development", "test"] = "development"
    database_url: SecretStr
    cors_origins: list[str] = Field(default_factory=list)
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
        return Settings()
    except (ValidationError, ValueError):
        raise RuntimeError(
            "Invalid backend configuration; check required settings and bounds"
        ) from None
