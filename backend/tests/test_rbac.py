"""Authorization invariants and PostgreSQL DDL checks, without connecting."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.auth.dependencies import Identity, require_ready, require_user
from app.models import Base
from app.rbac import dependencies, service
from app.rbac.models import FinanceGrant, Role
from app.rbac.permissions import (
    ADMIN_CODES,
    CATALOG,
    FINANCE_FUTURE,
    FINANCE_VIEW,
    SEED_ROLES,
    evaluate_permissions,
)
from app.rbac.schemas import CreateUser, EditUser


def test_seven_roles_and_custom_role_rows_are_not_an_enum():
    assert len(SEED_ROLES) == 7
    assert {"admin", "accountant", "designer", "supervisor", "operator", "fabricator", "qc"} == set(
        SEED_ROLES
    )
    assert len(CATALOG) == 34
    assert {CATALOG[code] for code in CATALOG if code.startswith("fitters.")} == {"ordinary"}
    assert not hasattr(Role.__table__.c.key.type, "enums")


@pytest.mark.parametrize("role", list(SEED_ROLES))
def test_finance_view_is_admin_default_or_individual_only(role):
    result = evaluate_permissions(
        active=True, role_keys={role}, role_codes=set(CATALOG), individual_views=set()
    )
    assert result & FINANCE_VIEW == (FINANCE_VIEW if role == "admin" else frozenset())
    assert result & ADMIN_CODES == (ADMIN_CODES if role == "admin" else frozenset())
    assert not (result & FINANCE_FUTURE)


def test_individual_finance_grant_never_expires_implicitly_or_delegates():
    assert "expires_at" not in FinanceGrant.__table__.c
    result = evaluate_permissions(
        active=True,
        role_keys={"designer"},
        role_codes={"users.edit"},
        individual_views={"finance.profit.view", "finance.profit.edit"},
    )
    assert result == {"finance.profit.view"}
    revoked = evaluate_permissions(
        active=True, role_keys={"designer"}, role_codes=set(), individual_views=set()
    )
    assert not revoked
    assert not evaluate_permissions(
        active=False, role_keys={"admin"}, role_codes=set(CATALOG), individual_views=FINANCE_VIEW
    )


def test_custom_role_cannot_clone_admin_or_unknown_permissions():
    assert not evaluate_permissions(
        active=True,
        role_keys={"cloned-admin"},
        role_codes={"users.edit", "finance.net_profit.view", "unknown"},
        individual_views=set(),
    )


@pytest.mark.parametrize("role", [r for r in SEED_ROLES if r != "admin"])
def test_admin_endpoint_rejects_nonadmin_even_with_forged_management_permission(
    application,
    monkeypatch,
    role,
):
    from fastapi.testclient import TestClient

    identity = Identity(Mock(), SimpleNamespace(id=uuid4()), Mock())
    application.dependency_overrides[require_ready] = lambda: identity
    monkeypatch.setattr(dependencies, "effective_permissions", lambda *_: set(ADMIN_CODES))
    monkeypatch.setattr(dependencies, "role_keys", lambda *_: {role})
    with TestClient(application) as client:
        for path in [
            "/api/v1/users",
            "/api/v1/roles",
            "/api/v1/permissions",
            "/api/v1/audit-events",
        ]:
            assert client.get(path).status_code == 403
        target = uuid4()
        assert client.post("/api/v1/users", json={}).status_code == 403
        assert client.put(f"/api/v1/users/{target}/roles", json={}).status_code == 403
        assert client.post(f"/api/v1/users/{target}/password-reset", json={}).status_code == 403
    application.dependency_overrides.clear()


def test_mutation_service_rechecks_admin_after_role_revocation(monkeypatch):
    actor = SimpleNamespace(id=uuid4(), active=True, auth_version=1, must_change_password=False)
    db = Mock()
    db.scalar.side_effect = [SimpleNamespace(id=uuid4()), actor]
    identity = Identity(db, actor, SimpleNamespace(auth_version=1))
    monkeypatch.setattr(service, "role_keys", lambda *_: {"designer"})
    with pytest.raises(HTTPException) as error:
        service.lock_admin(identity, "users.edit")
    assert error.value.status_code == 403
    db.commit.assert_not_called()


def test_last_active_admin_cannot_be_disabled_or_stripped(monkeypatch):
    admin = SimpleNamespace(id=uuid4())
    user = SimpleNamespace(id=uuid4(), active=True)
    monkeypatch.setattr(service, "role_keys", lambda *_: {"admin"})
    monkeypatch.setattr(service, "active_admin_count", lambda *_: 1)
    for args in [{"active": False}, {"remaining_roles": {uuid4()}}]:
        with pytest.raises(HTTPException) as error:
            service.guard_last_admin(Mock(), admin, user, **args)
        assert error.value.status_code == 409
    monkeypatch.setattr(service, "active_admin_count", lambda *_: 2)
    service.guard_last_admin(Mock(), admin, user, active=False)


def test_stale_edits_rejected_without_mutation():
    with pytest.raises(HTTPException) as error:
        service.check_version(SimpleNamespace(version=2), 1)
    assert error.value.status_code == 409


@pytest.mark.parametrize(
    "active,version,kind",
    [(False, 1, "authenticated"), (True, 2, "authenticated"), (True, 1, "prelogin")],
)
def test_disabled_changed_password_and_prelogin_have_no_authority(active, version, kind):
    db = Mock()
    db.scalar.return_value = SimpleNamespace(active=active, auth_version=version)
    session = SimpleNamespace(kind=kind, user_id=uuid4(), auth_version=1)
    with pytest.raises(HTTPException) as error:
        require_user((db, session))
    assert error.value.status_code == 401


def test_mandatory_password_change_blocks_regular_access():
    with pytest.raises(HTTPException):
        require_ready(Identity(Mock(), SimpleNamespace(must_change_password=True), Mock()))


def test_profile_contract_cannot_assign_roles_or_permissions():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EditUser(expected_version=1, roles=["admin"])
    with pytest.raises(ValidationError):
        CreateUser(
            email="x@example.test",
            display_name=" ",
            initial_password="long password here",
            role_ids=[uuid4()],
        )


def test_schema_is_only_ten_auth_tables_with_restrictive_finance_constraint():
    assert len([t for t in Base.metadata.tables.values() if t.schema == "cris_auth"]) == 11
    assert all(t.schema in {"cris_auth", "cris_erp"} for t in Base.metadata.tables.values())
    dialect = postgresql.dialect()
    tables = "\n".join(
        str(CreateTable(t).compile(dialect=dialect))
        for t in Base.metadata.sorted_tables
        if t.schema == "cris_auth"
    )
    assert "ON DELETE CASCADE" not in tables
    assert "octet_length(token_hash) = 32" in tables
    assert "view_only_grant" in tables and "finance_view" in tables
    indexes = "\n".join(
        str(CreateIndex(i).compile(dialect=dialect)) for i in FinanceGrant.__table__.indexes
    )
    assert (
        "UNIQUE INDEX uq_active_finance_grant" in indexes and "WHERE revoked_at IS NULL" in indexes
    )
    assert "work_orders" not in tables


def test_all_model_columns_are_in_frozen_migration():
    import runpy
    from pathlib import Path

    migration = runpy.run_path(
        str(Path(__file__).parents[1] / "alembic/versions/0001_auth_rbac.py")
    )
    sql = "\n".join(migration["STATEMENTS"])
    assert sql.count("CREATE TABLE cris_auth.") == 10
    assert "expires_at" not in str(
        CreateTable(FinanceGrant.__table__).compile(dialect=postgresql.dialect())
    )
    for table in Base.metadata.sorted_tables:
        if table.schema != "cris_auth" or table.name in {"users", "user_permission_overrides"}:
            continue
        expected = str(CreateTable(table).compile(dialect=postgresql.dialect())).strip()
        assert expected in sql
    assert "INSERT INTO cris_auth.users" not in sql
    assert "DROP " not in sql
    assert "CREATE SCHEMA" not in sql
    assert "CREATE EXTENSION" not in sql


def test_role_and_finance_services_deny_forbidden_grants_before_writes(monkeypatch):
    monkeypatch.setattr(service, "lock_admin", lambda *_: None)
    identity = Identity(Mock(), Mock(), Mock())
    for code in ["finance.profit.edit", "finance.net_profit.approve", "users.edit", "unknown"]:
        with pytest.raises(HTTPException) as error:
            service.finance_view(identity, uuid4(), code)
        assert error.value.status_code == 403
    identity.db.commit.assert_not_called()


def test_no_catalog_write_endpoint_exists(application):
    for route in application.routes:
        if getattr(route, "path", None) == "/api/v1/permissions":
            assert route.methods == {"GET"}


def test_no_secret_or_password_fields_in_employee_response():
    from app.auth.schemas import UserView

    assert not (
        {"password_hash", "password", "token_hash", "csrf_token_hash"} & set(UserView.model_fields)
    )


def test_additional_custom_role_creation_needs_no_schema_change(monkeypatch):
    from app.rbac.schemas import CreateRole

    monkeypatch.setattr(service, "lock_admin", lambda *_: None)
    db = Mock()
    db.scalar.return_value = None
    identity = Identity(db, SimpleNamespace(id=uuid4()), SimpleNamespace(last_seen_at=None))
    role = service.create_role(identity, CreateRole(key="planning", name="Planning"))
    assert role.key == "planning" and not role.protected
    assert any(getattr(c.args[0], "action", None) == "role.created" for c in db.add.call_args_list)
    db.commit.assert_called_once()
