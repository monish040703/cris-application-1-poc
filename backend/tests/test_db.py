import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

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


def test_engine_is_lazy_and_metadata_empty(settings, monkeypatch):
    def forbidden_connect(*args, **kwargs):
        raise AssertionError("Engine creation must not connect")

    monkeypatch.setattr("psycopg.connect", forbidden_connect)
    engine = build_engine(settings)
    assert engine.pool.size() == 5
    assert engine.echo is False
    assert engine.hide_parameters is True
    assert not Base.metadata.tables
    engine.dispose()


@pytest.mark.integration
def test_isolated_postgresql_select_only():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL only for an approved isolated test database")
    configured = Settings(_env_file=None, app_env="test", database_url=url)
    engine = build_engine(configured)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        engine.dispose()
