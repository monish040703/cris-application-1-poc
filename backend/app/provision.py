"""One-time initial Admin preparation. Never invoked on startup or via HTTP.

Run only after separate SQL/privilege/data-write approval. The operator must disable
this temporary provisioner credential/HBA entry after completion.
"""

import argparse
import os
import re
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import uuid4

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.audit import record_event
from app.auth.models import User
from app.auth.passwords import hash_password
from app.auth.schemas import EmailRequest, normalize_new_username
from app.auth.sessions import utcnow
from app.config import validate_database_url
from app.production_migration import (
    IDENTITY,
    PRODUCTION_TARGET,
    REQUIRED_REVISION,
    approval,
    production_url,
)
from app.rbac.models import Role, UserRole

PRODUCTION_PROVISIONER = "cris_erp_provisioner"


def production_bootstrap_config(value):
    target = production_url(value, role=PRODUCTION_PROVISIONER)
    approved = approval()
    if (
        approved.get("target_revision") != REQUIRED_REVISION
        or approved.get("first_admin_approved") is not True
        or approved.get("provisioner") != PRODUCTION_PROVISIONER
        or approved["owner"] == PRODUCTION_PROVISIONER
        or not isinstance(approved.get("first_admin_ticket"), str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}", approved["first_admin_ticket"])
    ):
        raise ValueError("Separate first-Admin approval is required")
    return target, approved


def verify_production_bootstrap(connection, approved):
    expected = (
        *PRODUCTION_TARGET,
        PRODUCTION_PROVISIONER,
        PRODUCTION_PROVISIONER,
        approved["owner"],
        approved["oid"],
        approved["marker"],
        17,
        False,
    )
    if tuple(connection.exec_driver_sql(IDENTITY).one()) != expected:
        raise ValueError("Unexpected production bootstrap identity")
    revision = (
        connection.exec_driver_sql("SELECT version_num FROM cris_auth.alembic_version")
        .scalars()
        .all()
    )
    if revision != [REQUIRED_REVISION]:
        raise ValueError("Unexpected production revision")
    restricted = connection.exec_driver_sql("""
        SELECT EXISTS (SELECT FROM pg_roles r WHERE rolname=current_user AND rolcanlogin
            AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
            AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid))
        AND NOT has_database_privilege(current_database(),'CREATE,TEMP')
        AND NOT EXISTS (SELECT FROM pg_namespace n
            WHERE nspname IN ('public','cris_auth','cris_erp')
            AND has_schema_privilege(n.oid,'CREATE'))
    """).scalar_one()
    if restricted is not True:
        raise ValueError("Production provisioner privileges are too broad")


def bootstrap(db, email, name, password, *, username=None):
    """Transaction advisory lock serializes first-Admin attempts without role UPDATE grants."""
    now = utcnow()
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": 27190401})
    admin = db.scalar(select(Role).where(Role.key == "admin"))
    if not admin or not admin.active or not admin.protected:
        raise ValueError("Reviewed role catalog is required")
    if db.scalar(select(UserRole.user_id).where(UserRole.role_id == admin.id).limit(1)):
        raise ValueError("Admin already provisioned; use normal Admin account management")
    user_id = uuid4()
    user = User(
        id=user_id,
        username=normalize_new_username(username)
        if username is not None
        else "legacy-" + user_id.hex,
        normalized_email=EmailRequest(email=email).email if email else None,
        display_name=name.strip(),
        password_hash=hash_password(password),
        active=True,
        must_change_password=True,
        auth_version=1,
        version=1,
        created_at=now,
        updated_at=now,
    )
    if not user.display_name:
        raise ValueError("Display name is required")
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role_id=admin.id, assigned_by=None, assigned_at=now))
    record_event(
        db,
        actor_id=None,
        action="admin.bootstrapped",
        target_type="user",
        target_id=user.id,
        at=now,
        details={"reason": "operator_cli_bootstrap"},
    )
    db.commit()


def main():
    parser = argparse.ArgumentParser(description="Approved first-Admin bootstrap")
    parser.add_argument("--execute-approved-bootstrap", action="store_true")
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    if not args.execute_approved_bootstrap:
        raise SystemExit("Execution requires explicit operator approval and the execution flag")
    value = os.environ.get("BOOTSTRAP_DATABASE_URL", "")
    try:
        approved = None
        connect_args = {}
        if args.production:
            target, approved = production_bootstrap_config(value)
            connect_args = {"hostaddr": PRODUCTION_TARGET[0]}
        else:
            target = make_url(validate_database_url(value))
            if (target.host, target.port) != ("127.0.0.1", 55432) or target.database not in {
                "cris_application_1_poc_dev",
                "cris_application_1_poc_test",
            }:
                raise ValueError("Unapproved bootstrap target")
        if not sys.stdin.isatty():
            raise ValueError("An interactive terminal is required")
        engine = create_engine(
            target, poolclass=NullPool, hide_parameters=True, echo=False, connect_args=connect_args
        )
        try:
            with Session(engine) as db:
                if approved is not None:
                    verify_production_bootstrap(db.connection(), approved)
                username = normalize_new_username(input("Initial Admin username: "))
                email = input("Initial Admin recovery email (optional): ").strip() or None
                name = input("Initial Admin display name: ")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", GetPassWarning)
                    password = getpass("Initial password (hidden): ")
                    if password != getpass("Confirm password (hidden): "):
                        raise ValueError("Password confirmation does not match")
                bootstrap(db, email, name, password, username=username)
        finally:
            engine.dispose()
    except Exception:
        raise SystemExit("Bootstrap failed; no credentials or inputs are printed") from None
    print("Bootstrap completed. Disable the temporary provisioner credential and HBA entry now.")


if __name__ == "__main__":
    main()
