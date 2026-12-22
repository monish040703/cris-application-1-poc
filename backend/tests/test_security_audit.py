"""Recovery, throttling and transaction contracts with no real database writes."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy.dialects import postgresql

from app.audit import AuditEvent, record_event
from app.auth import recovery
from app.auth.models import PasswordResetToken, User
from app.auth.schemas import ResetRequest
from app.auth.sessions import digest, new_token
from app.auth.throttle import WINDOW, bucket_key, count_attempt, throttle
from app.db import get_db

NOW = datetime(2026, 11, 18, 12, tzinfo=UTC)


def test_audit_metadata_allowlist_rejects_sensitive_payload():
    db = Mock()
    for key in ["password", "token", "cookie", "email", "signed_url", "password_hash"]:
        with pytest.raises(ValueError):
            record_event(
                db,
                actor_id=None,
                action="test",
                target_type="user",
                target_id=None,
                at=NOW,
                details={key: "secret"},
            )
    db.add.assert_not_called()
    record_event(
        db,
        actor_id=uuid4(),
        action="permission.changed",
        target_type="user",
        target_id=uuid4(),
        at=NOW,
        details={"permission": "finance.profit.view"},
    )
    event = db.add.call_args.args[0]
    assert isinstance(event, AuditEvent) and event.request_id and event.occurred_at == NOW


def test_failed_commit_is_rolled_back_and_closed_by_request_dependency():
    session = Mock()
    session.in_transaction.return_value = True
    session.commit.side_effect = RuntimeError("simulated audit constraint failure")
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(session_factory=lambda: session))
    )
    scope = get_db(request)
    db = next(scope)
    record_event(db, actor_id=None, action="test", target_type="user", target_id=None, at=NOW)
    with pytest.raises(RuntimeError):
        db.commit()
    scope.close()
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_hmac_throttle_keys_are_purpose_separated_not_raw_identifier_hashes():
    key = bucket_key("private test key", "login:account", "employee@example.test")
    assert len(key) == 32 and key != digest("employee@example.test")
    assert key != bucket_key("private test key", "recovery:account", "employee@example.test")
    assert key != bucket_key("different key", "login:account", "employee@example.test")


def test_throttle_block_window_and_reset():
    db = Mock()
    value = SimpleNamespace(window_start=NOW, failure_count=4, blocked_until=None, updated_at=NOW)
    db.scalar.return_value = value
    assert count_attempt(db, "secret", "login", "account", 5, NOW)
    assert not count_attempt(db, "secret", "login", "account", 5, NOW)
    assert value.blocked_until == NOW + WINDOW
    assert not count_attempt(db, "secret", "login", "account", 5, NOW + timedelta(seconds=1))
    assert count_attempt(db, "secret", "login", "account", 5, NOW + WINDOW)
    assert value.failure_count == 1
    sql = str(db.execute.call_args_list[0].args[0].compile(dialect=postgresql.dialect()))
    assert "ON CONFLICT" in sql


def test_throttle_commits_denial_event_and_ignores_forwarded_headers(monkeypatch):
    from app.auth import throttle as module

    decisions = iter([True, False])
    identities = []

    def attempt(db, secret, purpose, identity, limit, now):
        identities.append(identity)
        return next(decisions)

    monkeypatch.setattr(module, "count_attempt", attempt)
    db = Mock()
    settings = SimpleNamespace(auth_throttle_hmac_key=SecretStr("secret"))
    request = SimpleNamespace(
        client=SimpleNamespace(host="127.0.0.1"), headers={"x-forwarded-for": "evil-spoof"}
    )
    with pytest.raises(HTTPException) as error:
        throttle(db, settings, request, "login", "normalized@example.test", NOW)
    assert error.value.status_code == 429 and error.value.headers["Retry-After"] == "900"
    assert identities == ["normalized@example.test", "127.0.0.1"]
    db.commit.assert_called_once()


@pytest.mark.parametrize(
    "used,expired,active", [(True, False, True), (False, True, True), (False, False, False)]
)
def test_used_expired_disabled_recovery_rejected(monkeypatch, used, expired, active):
    monkeypatch.setattr(recovery, "throttle", Mock())
    monkeypatch.setattr(recovery, "utcnow", lambda: NOW)
    value = PasswordResetToken(
        id=uuid4(),
        user_id=uuid4(),
        token_hash=digest(new_token()),
        created_at=NOW - timedelta(minutes=1),
        expires_at=NOW if expired else NOW + timedelta(minutes=30),
        used_at=NOW if used else None,
    )
    user = SimpleNamespace(active=active)
    db = Mock()
    db.scalar.side_effect = [value, user, value]
    with pytest.raises(HTTPException) as error:
        recovery.confirm_recovery(
            db,
            Mock(),
            ResetRequest(token=new_token(), new_password="a unique recovery phrase 984"),
            Mock(),
            Mock(),
        )
    assert error.value.status_code == 400
    db.commit.assert_called_once()


def test_successful_recovery_invalidates_all_sessions_and_sibling_tokens(monkeypatch):
    monkeypatch.setattr(recovery, "throttle", Mock())
    monkeypatch.setattr(recovery, "utcnow", lambda: NOW)
    user = User(id=uuid4(), active=True, auth_version=1, version=1, must_change_password=True)
    value = PasswordResetToken(
        id=uuid4(),
        user_id=user.id,
        token_hash=digest(new_token()),
        created_at=NOW - timedelta(minutes=1),
        expires_at=NOW + timedelta(minutes=30),
        used_at=None,
    )
    prelogin = SimpleNamespace(revoked_at=None)
    db = Mock()
    db.scalar.side_effect = [value, user, value]
    recovery.confirm_recovery(
        db,
        prelogin,
        ResetRequest(token=new_token(), new_password="a unique recovery phrase 984"),
        Mock(),
        Mock(),
    )
    assert user.auth_version == 2 and not user.must_change_password
    assert user.password_hash.startswith("$argon2id$") and prelogin.revoked_at == NOW
    sql = "\n".join(
        str(call.args[0].compile(dialect=postgresql.dialect()))
        for call in db.execute.call_args_list
    )
    assert "UPDATE cris_auth.sessions" in sql
    assert "UPDATE cris_auth.password_reset_tokens" in sql and "used_at" in sql
    db.commit.assert_called_once()


def test_mail_requires_explicit_configuration():
    assert not recovery.mail_available(SimpleNamespace(smtp_host=None, mail_from=None))


def test_smtp_sink_and_remote_transport_security(monkeypatch):
    from app.auth import recovery as module

    smtp = Mock()
    smtp.__enter__ = Mock(return_value=smtp)
    smtp.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(module.smtplib, "SMTP", lambda *a, **k: smtp)
    settings = SimpleNamespace(
        smtp_host="mail.example.test",
        smtp_port=587,
        smtp_username=None,
        smtp_password=None,
        mail_from="noreply@example.test",
        public_app_origin="https://erp.example.test",
    )
    module.send_recovery(settings, "employee@example.test", new_token())
    smtp.starttls.assert_called_once()
    assert "#token=" in smtp.send_message.call_args.args[0].get_content()
    smtp.reset_mock()
    settings.smtp_host = "127.0.0.1"
    module.send_recovery(settings, "employee@example.test", new_token())
    smtp.starttls.assert_not_called()


def test_known_unknown_recovery_have_same_public_response(monkeypatch):
    from app.auth.schemas import EmailRequest

    monkeypatch.setattr(recovery, "throttle", Mock())
    send = Mock()
    monkeypatch.setattr(recovery, "send_recovery", send)
    configured = SimpleNamespace(smtp_host="127.0.0.1", mail_from="test@example.test")
    known = SimpleNamespace(id=uuid4(), active=True, normalized_email="test@example.test")
    results = []
    for user in [known, None, SimpleNamespace(active=False)]:
        db = Mock()
        db.scalar.return_value = user
        results.append(
            recovery.request_recovery(
                db, EmailRequest(email="test@example.test"), Mock(), configured
            )
        )
        db.commit.assert_called_once()
    assert results[0] == results[1] == results[2]
    send.assert_called_once()
    assert "token" not in repr(results)


def test_audit_events_share_server_request_id_not_caller_payload():
    from app.audit import request_id_context

    db = Mock()
    server_id = uuid4()
    scope = request_id_context.set(server_id)
    try:
        for action in ["user.recovery_initiated", "recovery.requested"]:
            record_event(
                db, actor_id=None, action=action, target_type="user", target_id=None, at=NOW
            )
    finally:
        request_id_context.reset(scope)
    assert all(call.args[0].request_id == server_id for call in db.add.call_args_list)


def test_api_request_ids_are_generated_and_not_trusted_from_headers(client):
    from uuid import UUID

    caller_id = str(uuid4())
    response = client.get("/api/v1/health/live", headers={"x-request-id": caller_id})
    assert UUID(response.headers["x-request-id"]) and response.headers["x-request-id"] != caller_id
