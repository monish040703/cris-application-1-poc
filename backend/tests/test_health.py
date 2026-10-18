from unittest.mock import Mock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db import get_db


def test_live_never_requests_a_database(application, client):
    def forbidden_dependency():
        raise AssertionError("Liveness must not open a database session")

    application.dependency_overrides[get_db] = forbidden_dependency
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["cache-control"] == "no-store"


def test_ready_success(application, client):
    session = Mock()
    application.dependency_overrides[get_db] = lambda: session
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["cache-control"] == "no-store"
    assert str(session.execute.call_args.args[0]) == "SELECT 1"


def test_ready_failure_does_not_leak_details(application, client, caplog):
    session = Mock()
    session.execute.side_effect = OperationalError(
        "SELECT 1",
        {},
        Exception("sensitive-password-and-host"),
    )
    application.dependency_overrides[get_db] = lambda: session
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert response.headers["cache-control"] == "no-store"
    assert "sensitive-password-and-host" not in response.text + caplog.text


def test_exact_cors_allowlist(main_module, settings):
    configured = settings.model_copy(update={"cors_origins": ["http://localhost:5173"]})
    with TestClient(main_module.create_app(configured)) as client:
        allowed = client.get("/api/v1/health/live", headers={"Origin": "http://localhost:5173"})
        denied = client.get("/api/v1/health/live", headers={"Origin": "https://untrusted.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers
    assert "access-control-allow-credentials" not in allowed.headers
