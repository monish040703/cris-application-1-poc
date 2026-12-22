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


def test_production_entry_serves_only_real_build_on_company_hostname(
    main_module, monkeypatch, tmp_path
):
    import runpy

    from fastapi.testclient import TestClient

    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+psycopg://cris_erp_runtime@127.0.0.1:5432/cris_erp_production",
        public_app_origin="https://erp.crisgroup.co.in",
        auth_throttle_hmac_key="x" * 40,
    )
    app = main_module.create_app(settings)
    monkeypatch.setattr(main_module, "app", app)
    monkeypatch.setenv("CRIS_STATIC_DIR", str(tmp_path))
    (tmp_path / "index.html").write_text("<h1>Production build test</h1>")
    marker = tmp_path / "cris-build-mode.txt"
    marker.write_text("demo")
    with pytest.raises(RuntimeError, match="real-mode"):
        runpy.run_module("app.production")
    marker.write_text("real")
    runpy.run_module("app.production")
    with TestClient(app, base_url="https://erp.crisgroup.co.in") as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/v1/health/live").status_code == 200
        assert client.get("/", headers={"host": "unknown.test"}).status_code == 400


def test_startup_diagnostics_show_field_names_without_inputs(monkeypatch):
    from app.config import load_settings

    monkeypatch.setenv("CRIS_DISABLE_DOTENV", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://local@127.0.0.1:55433/local")
    monkeypatch.setenv("PUBLIC_APP_ORIGIN", "http://127.0.0.1:5443/private")
    monkeypatch.setenv("AUTH_THROTTLE_HMAC_KEY", "do-not-disclose")
    with pytest.raises(RuntimeError) as error:
        load_settings()
    assert "PUBLIC_APP_ORIGIN" in str(error.value)
    assert "AUTH_THROTTLE_HMAC_KEY" in str(error.value)
    assert "do-not-disclose" not in str(error.value)
    assert "/private" not in str(error.value)
