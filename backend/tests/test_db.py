import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import Settings
from app.db import build_engine, get_db
from app.models import Base


@pytest.mark.parametrize("active_transaction", [True, False])
def test_session_cleanup(active_transaction):
    session = Mock()
    session.in_transaction.return_value = active_transaction
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                session_factory=lambda: session,
            )
        )
    )
    dependency = get_db(request)
    assert next(dependency) is session
    dependency.close()
    assert session.rollback.call_count == int(active_transaction)
    session.close.assert_called_once()
    session.commit.assert_not_called()


def test_session_closes_even_if_rollback_fails():
    session = Mock()
    session.rollback.side_effect = RuntimeError("rollback failed")
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                session_factory=lambda: session,
            )
        )
    )
    dependency = get_db(request)
    next(dependency)
    with pytest.raises(RuntimeError):
        dependency.close()
    session.close.assert_called_once()


def test_startup_does_not_connect_and_shutdown_disposes(main_module, settings, monkeypatch):
    engine = Mock()
    monkeypatch.setattr(main_module, "build_engine", lambda _: engine)
    with TestClient(main_module.create_app(settings)) as client:
        assert client.get("/api/v1/health/live").status_code == 200
        engine.connect.assert_not_called()
    engine.dispose.assert_called_once()


def test_engine_is_lazy_and_prepared_auth_metadata_only(settings, monkeypatch):
    def forbidden_connect(*args, **kwargs):
        raise AssertionError("Engine creation must not connect")

    monkeypatch.setattr("psycopg.connect", forbidden_connect)
    engine = build_engine(settings)
    assert engine.pool.size() == 5
    assert engine.echo is False
    assert engine.hide_parameters is True
    # Auth definitions are prepared; startup still must never create/connect.
    assert all(t.schema in {"cris_auth", "cris_erp"} for t in Base.metadata.tables.values())
    engine.dispose()


@pytest.mark.integration
def test_isolated_postgresql_select_and_permissions():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL only for an approved isolated test database")
    configured = Settings(_env_file=None, app_env="test", database_url=url)
    target = make_url(configured.database_url.get_secret_value())
    # Phase 1B approval covers this dedicated target only. Check before connecting.
    assert (target.host, target.port, target.database, target.username) == (
        "127.0.0.1",
        55432,
        "cris_application_1_poc_test",
        "cris_poc_test",
    )
    engine = build_engine(configured)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
            assert connection.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "current_setting('transaction_read_only')"
                )
            ).one() == ("cris_application_1_poc_test", "cris_poc_test", "on")
            privileges = connection.execute(
                text(
                    "SELECT has_database_privilege(current_user, current_database(), 'CREATE'), "
                    "has_database_privilege(current_user, current_database(), 'TEMP'), "
                    "has_database_privilege(current_user, "
                    "'cris_application_1_poc_dev', 'CONNECT'), "
                    "has_schema_privilege(current_user, 'public', 'CREATE'), "
                    "pg_has_role(current_user, 'cris_poc_test_owner', 'MEMBER')"
                )
            ).one()
            assert not any(privileges)
            role_flags = connection.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            ).one()
            assert not any(role_flags)
            assert (
                connection.execute(
                    text(
                        "SELECT count(*) FROM pg_tables "
                        "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
                    )
                ).scalar_one()
                == 0
            )
    finally:
        engine.dispose()
