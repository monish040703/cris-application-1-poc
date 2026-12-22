"""Pure and HTTP security tests; no database/schema operations."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth import service
from app.auth.dependencies import check_origin, session_context
from app.auth.models import LoginSession, User
from app.auth.passwords import hash_password, needs_rehash, validate_password, verify_password
from app.auth.schemas import LoginRequest, ResetRequest
from app.auth.sessions import (
    ABSOLUTE,
    COOKIE,
    IDLE,
    clear_cookie,
    create_session,
    digest,
    new_token,
    require_recent,
    resolve_session,
    session_valid,
    set_cookie,
    verify_csrf,
)
from app.config import Settings

NOW = datetime(2026, 11, 18, 12, tzinfo=UTC)
PASSWORD = "distinct factory phrase 9482"


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("Database access not authorized in unit tests")

    monkeypatch.setattr("psycopg.connect", fail)


@pytest.fixture
def configured():
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test@127.0.0.1:1/test",
        public_app_origin="https://127.0.0.1:5173",
        auth_throttle_hmac_key="unit-test-key-not-for-use-" * 3,
    )


@pytest.fixture
def auth_client(application, configured):
    application.state.settings = configured
    with TestClient(application, base_url="https://testserver") as client:
        yield client


@pytest.fixture
def employee():
    return User(
        id=uuid4(),
        normalized_email="employee@example.test",
        display_name="Test employee",
        password_hash=hash_password(PASSWORD),
        active=True,
        must_change_password=False,
        auth_version=1,
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )


def row(**changes):
    values = dict(
        id=uuid4(),
        kind="authenticated",
        user_id=uuid4(),
        auth_version=1,
        token_hash=digest(new_token()),
        csrf_token_hash=digest(new_token()),
        created_at=NOW,
        last_seen_at=NOW,
        absolute_expires_at=NOW + ABSOLUTE,
        revoked_at=None,
        reauthenticated_at=NOW,
    )
    return LoginSession(**{**values, **changes})


def test_argon2id_hash_salts_and_verifies_without_truncation():
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first.startswith("$argon2id$") and first != second
    assert verify_password(first, PASSWORD) and not needs_rehash(first)
    assert not verify_password(first, PASSWORD + "x")
    assert not verify_password("invalid", PASSWORD)
    assert not verify_password(first, "x" * 129)


@pytest.mark.parametrize("password", ["short", "x" * 129, "Password123456", "123456789012"])
def test_password_policy_rejects_length_and_common_values(password):
    with pytest.raises(ValueError):
        validate_password(password)


@pytest.mark.parametrize("password", ["x" * 12, "x" * 128, "words and symbols !"])
def test_no_unapproved_composition_requirement(password):
    validate_password(password)


@pytest.mark.parametrize("seconds,valid", [(1799, True), (1800, False), (1801, False)])
def test_idle_boundary(seconds, valid):
    assert session_valid(row(), NOW + timedelta(seconds=seconds)) == valid


@pytest.mark.parametrize("seconds,valid", [(-1, True), (0, False), (1, False)])
def test_absolute_boundary_ignores_recent_activity(seconds, valid):
    deadline = NOW + ABSOLUTE
    assert (
        session_valid(
            row(last_seen_at=deadline - timedelta(minutes=1)), deadline + timedelta(seconds=seconds)
        )
        == valid
    )


def test_revoked_expired_and_bad_cookie_denied():
    assert not session_valid(row(revoked_at=NOW), NOW)
    db = Mock()
    for value in [None, "", "a", "a" * 10000]:
        with pytest.raises(HTTPException):
            resolve_session(db, value, NOW)
    db.scalar.assert_not_called()
    db.scalar.return_value = row(last_seen_at=NOW - IDLE)
    with pytest.raises(HTTPException):
        resolve_session(db, new_token(), NOW)


def test_session_tokens_are_random_digests_and_rotation_preserves_deadline(employee):
    db = Mock()
    value, token, csrf = create_session(db, NOW, employee)
    assert len(token) == len(csrf) == 43 and token != csrf
    assert value.token_hash == digest(token) and value.csrf_token_hash == digest(csrf)
    assert token not in repr(value.__dict__) and csrf not in repr(value.__dict__)
    assert value.absolute_expires_at == NOW + ABSOLUTE
    anon, _, _ = create_session(db, NOW)
    assert anon.user_id is None and anon.absolute_expires_at == NOW + timedelta(minutes=10)
    rotated, _, _ = create_session(db, NOW, employee, NOW + timedelta(minutes=7))
    assert rotated.absolute_expires_at == NOW + timedelta(minutes=7)


def test_csrf_is_bound_to_session_and_recent_auth_expires():
    csrf = new_token()
    value = row(csrf_token_hash=digest(csrf))
    verify_csrf(value, csrf)
    for invalid in [None, "", new_token(), csrf[:-1]]:
        with pytest.raises(HTTPException):
            verify_csrf(value, invalid)
    require_recent(value, NOW + timedelta(seconds=299))
    for invalid in [value, row(reauthenticated_at=None)]:
        with pytest.raises(HTTPException):
            require_recent(invalid, NOW + timedelta(minutes=5))


def test_cookie_attributes_and_matching_clear():
    response = Response()
    set_cookie(response, new_token())
    value = response.headers["set-cookie"]
    assert value.startswith(COOKIE + "=") and "Domain=" not in value
    for flag in ["Secure", "HttpOnly", "SameSite=lax", "Path=/"]:
        assert flag in value
    assert response.headers["cache-control"] == "no-store"
    clear = Response()
    clear_cookie(clear)
    assert "Max-Age=0" in clear.headers["set-cookie"] and "Secure" in clear.headers["set-cookie"]


def test_origin_exact_matching(configured):
    check_origin(SimpleNamespace(headers={"origin": configured.public_app_origin}), configured)
    for origin in [None, "null", "https://evil.test", configured.public_app_origin + ".evil"]:
        with pytest.raises(HTTPException):
            check_origin(SimpleNamespace(headers={"origin": origin}), configured)


@pytest.mark.parametrize(
    "changes",
    [
        {"public_app_origin": "http://127.0.0.1:5173"},
        {"public_app_origin": "https://user:private@example.test"},
        {"public_app_origin": "https://example.test/path"},
        {"auth_throttle_hmac_key": "short"},
    ],
)
def test_configuration_rejects_unsafe_values(changes):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+psycopg://test@localhost/test", **changes)


def test_auth_fails_closed_while_health_still_works(client):
    assert client.get("/api/v1/auth/csrf").status_code == 503
    assert client.get("/api/v1/health/live").status_code == 200


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/v1/auth/me"),
        ("post", "/api/v1/auth/logout"),
        ("post", "/api/v1/auth/change-password"),
        ("post", "/api/v1/auth/reauthenticate"),
        ("get", "/api/v1/users"),
        ("post", "/api/v1/users"),
        ("patch", f"/api/v1/users/{uuid4()}"),
        ("put", f"/api/v1/users/{uuid4()}/roles"),
        ("get", "/api/v1/roles"),
        ("post", "/api/v1/roles"),
        ("patch", f"/api/v1/roles/{uuid4()}"),
        ("put", f"/api/v1/roles/{uuid4()}/permissions"),
        ("get", "/api/v1/permissions"),
        ("get", "/api/v1/audit-events"),
        ("post", f"/api/v1/users/{uuid4()}/finance-view-grants"),
        ("delete", f"/api/v1/users/{uuid4()}/finance-view-grants/finance.profit.view"),
        ("post", f"/api/v1/users/{uuid4()}/recovery"),
        ("post", f"/api/v1/users/{uuid4()}/password-reset"),
    ],
)
def test_protected_endpoints_reject_anonymous_without_connecting(auth_client, method, path):
    result = getattr(auth_client, method)(path)
    assert result.status_code == 401 and result.headers["cache-control"] == "no-store"


def test_validation_response_does_not_echo_passwords_or_extra_fields(application, configured):
    application.state.settings = configured
    application.dependency_overrides[session_context] = lambda: (Mock(), row())
    secret = "do-not-echo-private-password"
    with TestClient(application, base_url="https://testserver") as client:
        result = client.post(
            "/api/v1/auth/login", json={"email": "invalid", "password": secret, "roles": ["admin"]}
        )
    application.dependency_overrides.clear()
    assert result.status_code == 422 and secret not in result.text and '"input"' not in result.text


def test_strict_login_and_secret_schema_fields():
    with pytest.raises(ValidationError):
        LoginRequest(email="employee@example.test", password=PASSWORD, roles=["admin"])
    token = new_token()
    value = ResetRequest(token=token, new_password=PASSWORD)
    assert token not in repr(value) and PASSWORD not in repr(value)


def test_successful_login_rotates_session_and_commits_audit(monkeypatch, employee, configured):
    db = Mock()
    db.scalar.return_value = employee
    old = row(kind="prelogin", user_id=None)
    monkeypatch.setattr(service, "throttle", Mock())
    monkeypatch.setattr(service, "reset_account_failures", Mock())
    employee.username = "named.employee"
    employee.normalized_email = None
    user, token, csrf = service.login(
        db,
        old,
        LoginRequest(username="Named.Employee", password=PASSWORD),
        Mock(),
        configured,
    )
    assert user.id == employee.id and token != csrf and old.revoked_at
    assert any(
        getattr(c.args[0], "action", None) == "login.succeeded" for c in db.add.call_args_list
    )
    db.commit.assert_called_once()


@pytest.mark.parametrize("disabled,unknown", [(False, False), (True, False), (False, True)])
def test_invalid_disabled_unknown_have_generic_failure(
    monkeypatch, employee, configured, disabled, unknown
):
    db = Mock()
    employee.active = not disabled
    db.scalar.return_value = None if unknown else employee
    monkeypatch.setattr(service, "throttle", Mock())
    with pytest.raises(HTTPException) as error:
        service.login(
            db,
            row(),
            LoginRequest(
                email=employee.normalized_email, password=PASSWORD if disabled else "wrong"
            ),
            Mock(),
            configured,
        )
    assert (error.value.status_code, error.value.detail) == (401, "Invalid credentials")
    db.commit.assert_called_once()
    assert any(getattr(c.args[0], "action", None) == "login.failed" for c in db.add.call_args_list)


def test_401_removes_stale_cookie(auth_client):
    response = auth_client.get("/api/v1/auth/me")
    assert response.status_code == 401 and "Max-Age=0" in response.headers["set-cookie"]


def test_authenticated_mutations_require_origin_and_csrf(configured, monkeypatch):
    monkeypatch.setattr("app.auth.dependencies.utcnow", lambda: NOW)
    csrf = new_token()
    value = row(csrf_token_hash=digest(csrf))
    db = Mock()
    db.scalar.return_value = value
    request = SimpleNamespace(method="POST", cookies={COOKIE: new_token()}, headers={})
    with pytest.raises(HTTPException) as error:
        session_context(request, db, configured)
    assert error.value.status_code == 403
    request.headers = {"origin": configured.public_app_origin}
    with pytest.raises(HTTPException):
        session_context(request, db, configured)
    request.headers["x-csrf-token"] = csrf
    assert session_context(request, db, configured) == (db, value)


def test_logout_revokes_session_audits_and_clears_cookie(employee):
    from app.auth.dependencies import Identity
    from app.auth.routes import logout

    db = Mock()
    session = row()
    response = Response()
    logout(response, Identity(db, employee, session))
    assert session.revoked_at and "Max-Age=0" in response.headers["set-cookie"]
    assert db.add.call_args.args[0].action == "session.logout"
    db.commit.assert_called_once()


def test_rotated_csrf_logout_and_revoked_cookie_replay(auth_client, employee, configured):
    from app.db import get_db

    cookie, old_csrf, current_csrf = (new_token() for _ in range(3))
    session = row(
        user_id=employee.id,
        token_hash=digest(cookie),
        csrf_token_hash=digest(current_csrf),
        created_at=service.utcnow(),
        last_seen_at=service.utcnow(),
        absolute_expires_at=service.utcnow() + ABSOLUTE,
    )
    db = Mock()
    db.scalar.side_effect = [session, session, employee, session]
    auth_client.app.dependency_overrides[get_db] = lambda: db
    headers = {"Cookie": f"{COOKIE}={cookie}", "Origin": configured.public_app_origin}
    try:
        denied = auth_client.post(
            "/api/v1/auth/logout", headers={**headers, "X-CSRF-Token": old_csrf}
        )
        assert denied.status_code == 403
        assert session.revoked_at is None
        db.commit.assert_not_called()

        logged_out = auth_client.post(
            "/api/v1/auth/logout", headers={**headers, "X-CSRF-Token": current_csrf}
        )
        assert logged_out.status_code == 204 and "Max-Age=0" in logged_out.headers["set-cookie"]
        assert session.revoked_at is not None
        db.commit.assert_called_once()
        assert auth_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    finally:
        auth_client.app.dependency_overrides.pop(get_db, None)


def test_password_change_invalidates_existing_sessions(monkeypatch, employee, configured):
    from app.auth.dependencies import Identity
    from app.auth.schemas import ChangePasswordRequest

    db = Mock()
    db.scalar.return_value = employee
    monkeypatch.setattr(service, "throttle", Mock())
    service.change_password(
        Identity(db, employee, row()),
        ChangePasswordRequest(password=PASSWORD, new_password="new unique factory phrase 9482"),
        Mock(),
        configured,
    )
    assert employee.auth_version == 2 and employee.version == 2
    assert verify_password(employee.password_hash, "new unique factory phrase 9482")
    assert db.execute.call_count == 2
    assert db.add.call_args.args[0].action == "password.changed"
    db.commit.assert_called_once()


def test_failed_reauthentication_does_not_rotate_or_extend_session(
    monkeypatch, employee, configured
):
    from app.auth.dependencies import Identity

    db = Mock()
    db.scalar.return_value = employee
    value = row()
    monkeypatch.setattr(service, "throttle", Mock())
    with pytest.raises(HTTPException):
        service.reauthenticate(Identity(db, employee, value), "wrong password", Mock(), configured)
    assert value.absolute_expires_at == NOW + ABSOLUTE and value.revoked_at is None


def test_blank_optional_auth_placeholders_keep_foundation_configurable():
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test@localhost/test",
        public_app_origin="",
        auth_throttle_hmac_key="",
    )
    assert settings.public_app_origin is None and settings.auth_throttle_hmac_key is None


def test_database_failure_response_redacts_details(application, configured):
    from sqlalchemy.exc import OperationalError

    from app.db import get_db

    application.state.settings = configured
    db = Mock()
    db.scalar.side_effect = OperationalError(
        "private-sql", {}, Exception("private-credential-value")
    )
    application.dependency_overrides[get_db] = lambda: db
    with TestClient(application, base_url="https://testserver") as client:
        result = client.get("/api/v1/auth/me", headers={"cookie": f"{COOKIE}={new_token()}"})
    application.dependency_overrides.clear()
    assert result.status_code == 503
    assert "private-sql" not in result.text and "private-credential-value" not in result.text
