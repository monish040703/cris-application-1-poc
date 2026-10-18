import pytest
from pydantic import ValidationError

from app.config import Settings, load_settings


def test_requires_explicit_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    "changes",
    [
        {"database_url": "sqlite:///local.db"},
        {"database_url": "postgresql+psycopg://user@remote/db"},
        {"db_pool_size": 0},
        {"db_pool_timeout": 0},
        {"db_connect_timeout": 31},
        {"db_statement_timeout_ms": 0},
        {"app_env": "production"},
        {"cors_origins": ["*"]},
        {"cors_origins": ["https://example.com/path"]},
        {"cors_origins": ["https://user:secret@example.com"]},
    ],
)
def test_invalid_configuration(changes):
    values = {"database_url": "postgresql+psycopg://test@localhost/cris_test", **changes}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **values)


def test_secrets_are_hidden_in_settings_and_errors():
    secret = "never-display-this-password"
    configured = Settings(
        _env_file=None,
        database_url=f"postgresql+psycopg://test:{secret}@localhost/cris_test",
    )
    assert secret not in repr(configured)
    assert secret not in configured.model_dump_json()
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, database_url=f"invalid://test:{secret}")
    assert secret not in str(error.value)


def test_loader_hides_environment_parse_errors(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "invalid-sensitive-input")
    with pytest.raises(RuntimeError) as error:
        load_settings()
    assert "invalid-sensitive-input" not in str(error.value)


def test_remote_database_requires_verified_tls():
    configured = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user@isolated.example/test?sslmode=verify-full",
        cors_origins=["http://localhost:5173"],
    )
    assert configured.cors_origins == ["http://localhost:5173"]


def test_query_parameters_cannot_override_validated_database_host():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://test@localhost/test?host=remote.example",
        )


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    example = tmp_path / ".env"
    example.write_text("DB_POOL_SIZE=2\n")
    monkeypatch.setenv("DB_POOL_SIZE", "3")
    configured = Settings(
        _env_file=example,
        database_url="postgresql+psycopg://test@localhost/cris_test",
    )
    assert configured.db_pool_size == 3
