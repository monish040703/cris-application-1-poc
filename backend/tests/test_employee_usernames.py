import runpy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.auth.schemas import LoginRequest
from app.rbac import service
from app.rbac.schemas import AdminPasswordReset, CreateUser


def employee_request(**overrides):
    data = {
        "username": " Arun.Kumar ",
        "display_name": "Arun Kumar",
        "initial_password": "fictional test passphrase",
        "role_ids": [uuid4()],
    }
    return CreateUser(**(data | overrides))


def test_username_login_and_email_free_creation_contract():
    assert LoginRequest(username=" ARUN.Kumar ", password="test").username == "arun.kumar"
    assert employee_request().email is None
    assert employee_request().username == "arun.kumar"
    for invalid in ("legacy-unused", "name@corp", "two words", "AB"):
        with pytest.raises(ValidationError):
            employee_request(username=invalid)
    with pytest.raises(ValidationError):
        LoginRequest(username="employee", email="employee@example.test", password="test")
    with pytest.raises(ValidationError):
        LoginRequest(username="employee", password="test", roles=["admin"])


def test_duplicate_username_and_disabled_employee_creation(monkeypatch):
    monkeypatch.setattr(service, "lock_admin", Mock())
    monkeypatch.setattr(
        service, "validated_roles", Mock(return_value=[SimpleNamespace(id=uuid4(), key="fitter")])
    )
    monkeypatch.setattr(service, "hash_password", Mock(return_value="test-encoded"))
    db = Mock()
    identity = SimpleNamespace(db=db, user=SimpleNamespace(id=uuid4()), session=Mock())
    db.scalar.return_value = uuid4()
    with pytest.raises(HTTPException) as error:
        service.create_user(identity, employee_request())
    assert error.value.status_code == 409
    db.add.assert_not_called()
    db.scalar.return_value = None
    created = service.create_user(identity, employee_request(active=False))
    assert (created.username, created.normalized_email, created.active) == (
        "arun.kumar",
        None,
        False,
    )
    assert created.must_change_password
    db.commit.assert_called_once()


def test_admin_reset_uses_revocation_and_requires_first_login_change(monkeypatch):
    guard = Mock()
    update = Mock()
    user = SimpleNamespace(id=uuid4(), version=2)
    monkeypatch.setattr(service, "lock_admin", guard)
    monkeypatch.setattr(service, "load_target", Mock(return_value=user))
    monkeypatch.setattr(service, "update_password", update)
    identity = SimpleNamespace(db=Mock(), user=SimpleNamespace(id=uuid4()), session=Mock())
    payload = AdminPasswordReset(expected_version=2, temporary_password="fictional passphrase")
    service.reset_user_password(identity, user.id, payload)
    guard.assert_called_once_with(identity, "users.edit")
    assert update.call_args.kwargs == {"must_change": True}
    event = identity.db.add.call_args.args[0]
    assert event.action == "user.password_reset" and not event.details
    identity.db.commit.assert_called_once()


def test_additive_migration_and_fail_closed_rollback(monkeypatch):
    revision = runpy.run_path(
        str(Path(__file__).parents[1] / "alembic/versions/0008_employee_usernames.py")
    )
    assert revision["down_revision"] == "0007_drawing_file_decisions"
    execute = Mock()
    monkeypatch.setattr("alembic.op.execute", execute)
    context = SimpleNamespace(as_sql=False, opts={})
    monkeypatch.setattr("alembic.op.get_context", lambda: context)
    with pytest.raises(RuntimeError, match="separately approved"):
        revision["upgrade"]()
    execute.assert_not_called()
    context.as_sql = True
    revision["upgrade"]()
    ddl = "\n".join(x.args[0] for x in execute.call_args_list)
    assert "replace(id::text" in ddl and "UNIQUE (username)" in ddl
    assert "ck_users_username_normalized" in ddl
    assert "normalized_email DROP NOT NULL" in ddl
    with pytest.raises(RuntimeError, match="cannot preserve email-free"):
        revision["downgrade"]()


def test_username_rehearsal_identity_requires_the_exact_target(monkeypatch):
    from app import username_rehearsal as rehearsal
    from app.concurrency_target import MIGRATOR, OWNER

    nonce = "a" * 32
    monkeypatch.setenv("CRIS_USERNAME_REHEARSAL_NONCE", nonce)
    monkeypatch.setenv("CRIS_USERNAME_REHEARSAL_OID", "1234")
    connection = Mock()
    result = connection.exec_driver_sql.return_value
    identity = (
        *rehearsal.TARGET,
        MIGRATOR,
        MIGRATOR,
        "170011",
        False,
        OWNER,
        "cris-username-rehearsal:" + nonce,
    )
    result.one.return_value = identity
    result.scalar_one.return_value = 1234
    rehearsal.verify_target(connection)
    result.scalar_one.return_value = 1235
    with pytest.raises(RuntimeError, match="OID"):
        rehearsal.verify_target(connection)
    result.one.return_value = (*identity[:2], "cris_application_1_poc_concurrency", *identity[3:])
    with pytest.raises(RuntimeError, match="database identity"):
        rehearsal.verify_target(connection)
