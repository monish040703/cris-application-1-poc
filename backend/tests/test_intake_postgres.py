"""Opt-in live intake checks. All new fixtures live in a rolled-back transaction."""

import json
import os
import secrets
import stat
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker

from app.audit import AuditEvent
from app.config import Settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CRIS_RUN_INTAKE_POSTGRES") != "1", reason="Explicit live-test opt-in required"
    ),
]

DB = "cris_application_1_poc_test"
RUNTIME = "cris_poc_test"
MIGRATOR = "cris_poc_test_migrator"
ORIGIN = "https://cris-isolated.test"
URL = f"postgresql+psycopg://{RUNTIME}@127.0.0.1:55432/{DB}"
IDENTITY = """
SELECT current_database(), current_user, session_user, host(inet_server_addr()),
       inet_server_port(), current_setting('server_version_num'), pg_is_in_recovery()
"""


def private_path(key):
    name = os.environ.get(key)
    if not name:
        pytest.fail(f"{key} must point to a private file")
    path = Path(name)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        pytest.fail(f"{key} must be an absolute, regular private file")
    info = path.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        pytest.fail(f"{key} must belong to the operator and have mode 0600")
    return path


def expected(role):
    return (DB, role, role, "127.0.0.1", 55432, "170011", False)


@pytest.fixture
def operator_files(monkeypatch):
    for name in ("PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "PGSSLKEY", "PGSSLCERT"):
        monkeypatch.delenv(name, raising=False)
    if os.environ.get("TEST_DATABASE_URL") not in (None, URL):
        pytest.fail("Unexpected TEST_DATABASE_URL; use only the suite's fixed isolated target")
    runtime = private_path("CRIS_TEST_RUNTIME_PASSFILE")
    migrator = private_path("CRIS_TEST_MIGRATOR_PASSFILE")
    login = private_path("CRIS_TEST_ADMIN_FILE")
    with psycopg.connect(
        host="127.0.0.1",
        hostaddr="127.0.0.1",
        port=55432,
        dbname=DB,
        user=MIGRATOR,
        passfile=str(migrator),
        connect_timeout=4,
        options="-c default_transaction_read_only=on -c statement_timeout=5000",
    ) as conn:
        assert conn.execute(IDENTITY).fetchone() == expected(MIGRATOR)
        assert conn.execute("SELECT version_num FROM cris_auth.alembic_version").fetchall() == [
            ("0004_production_procurement",)
        ]
        assert conn.execute("SHOW transaction_read_only").fetchone() == ("on",)
    return runtime, login


def snapshots(connection):
    return tuple(
        connection.exec_driver_sql(query).all()
        for query in (
            "SELECT id, version, active, auth_version FROM cris_auth.users ORDER BY id",
            "SELECT user_id, role_id FROM cris_auth.user_roles ORDER BY 1,2",
            "SELECT id, last_seen_at, revoked_at FROM cris_auth.sessions ORDER BY id",
            "SELECT key, failure_count, blocked_until FROM cris_auth.auth_throttle_buckets "
            "ORDER BY key",
            "SELECT id, version, owner_id FROM cris_erp.work_orders ORDER BY id",
            "SELECT id FROM cris_erp.assignments ORDER BY id",
            "SELECT id FROM cris_erp.transfers ORDER BY id",
            "SELECT id FROM cris_auth.audit_events ORDER BY id",
            "SELECT actor_id, request_id FROM cris_erp.mutation_receipts ORDER BY 1,2",
            "SELECT next_number FROM cris_erp.number_counter ORDER BY id",
        )
    )


@pytest.fixture
def isolated_app(operator_files, main_module, monkeypatch):
    runtime, login_file = operator_files
    for name in ("PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "PGSSLKEY", "PGSSLCERT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PGHOSTADDR", "127.0.0.1")
    monkeypatch.setenv("PGPASSFILE", str(runtime))
    app = main_module.create_app(
        Settings(
            _env_file=None,
            app_env="test",
            database_url=URL,
            public_app_origin=ORIGIN,
            auth_throttle_hmac_key=secrets.token_urlsafe(48),
        )
    )
    engine = app.state.session_factory.kw["bind"]
    with engine.connect() as connection:
        tx = connection.begin()
        try:
            assert tuple(connection.exec_driver_sql(IDENTITY).one()) == expected(RUNTIME)
            assert connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "off"
            before = snapshots(connection)
            app.state.session_factory = sessionmaker(
                bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
            )
            yield app, connection, json.loads(login_file.read_text())
        finally:
            if tx.is_active:
                tx.rollback()
        assert snapshots(connection) == before, "Existing fixture baseline changed"


def request_api(client, method, path, *, csrf=True, **kwargs):
    headers = {"Origin": ORIGIN}
    if csrf and getattr(client, "csrf", None):
        headers["X-CSRF-Token"] = client.csrf
    return client.request(method, "/api/v1" + path, headers=headers, **kwargs)


def check(response, status):
    assert response.status_code == status, f"Expected {status}, received {response.status_code}"
    return response.json() if response.content else None


def sign_in(client, account, status=200):
    client.csrf = check(request_api(client, "GET", "/auth/csrf"), 200)["csrf_token"]
    result = check(request_api(client, "POST", "/auth/login", json=account), status)
    if status == 200:
        client.csrf = result["csrf_token"]


def add_account(admin, client, role_id, namespace, label, inactive=False, *, credentials=None):
    initial = secrets.token_urlsafe(36)
    password = secrets.token_urlsafe(36)
    email = f"{namespace}-{label}@example.test"
    new = check(
        request_api(
            admin,
            "POST",
            "/users",
            json={
                "email": email,
                "display_name": "Intake integration " + label,
                "initial_password": initial,
                "role_ids": [role_id],
            },
        ),
        201,
    )
    initial_login = {"email": email, "password": initial}
    if inactive:
        check(
            request_api(
                admin,
                "PATCH",
                "/users/" + new["id"],
                json={
                    "active": False,
                    "expected_version": new["version"],
                },
            ),
            200,
        )
        sign_in(client, initial_login, 401)
    else:
        sign_in(client, initial_login)
        check(
            request_api(
                client,
                "POST",
                "/auth/change-password",
                json={
                    "password": initial,
                    "new_password": password,
                },
            ),
            204,
        )
        sign_in(client, {"email": email, "password": password})
        if credentials is not None:
            credentials.update(email=email, password=password)
    return new["id"]


def order_snapshot(connection, id):
    return tuple(
        connection.execute(text(query), {"id": id}).all()
        for query in (
            "SELECT owner_id, stage, version FROM cris_erp.work_orders WHERE id=:id",
            "SELECT employee_id, stage, ended_at FROM cris_erp.assignments "
            "WHERE order_id=:id ORDER BY id",
            "SELECT actor_id, recipient_id, remarks FROM cris_erp.transfers "
            "WHERE order_id=:id ORDER BY id",
            "SELECT actor_id, action, details FROM cris_auth.audit_events "
            "WHERE target_id=:id ORDER BY id",
            "SELECT request_id FROM cris_erp.mutation_receipts "
            "WHERE order_id=:id ORDER BY request_id",
        )
    )


def test_authenticated_intake_and_rollback(isolated_app):
    app, connection, credentials = isolated_app
    assert credentials["email"] == "admin@cris-fixtures.example.test"
    namespace = "intake-" + uuid4().hex[:16]
    with (
        TestClient(app, base_url=ORIGIN) as admin,
        TestClient(app, base_url=ORIGIN) as accountant,
        TestClient(app, base_url=ORIGIN) as designer,
        TestClient(app, base_url=ORIGIN) as inactive,
        TestClient(app, base_url=ORIGIN) as unrelated,
    ):
        sign_in(admin, credentials)
        roles = {
            role["key"]: role["id"] for role in check(request_api(admin, "GET", "/roles"), 200)
        }
        accountant_id = add_account(admin, accountant, roles["accountant"], namespace, "accountant")
        designer_id = add_account(admin, designer, roles["designer"], namespace, "designer")
        inactive_id = add_account(admin, inactive, roles["designer"], namespace, "inactive", True)
        unrelated_id = add_account(admin, unrelated, roles["qc"], namespace, "unrelated")
        sign_in(
            inactive, {"email": credentials["email"], "password": secrets.token_urlsafe(36)}, 401
        )
        fields = dict(
            project=namespace,
            projectType="Fabrication",
            quantity="2.5",
            unit="pieces",
            start="2026-11-25",
            due="2026-11-26",
            priority="Urgent",
        )
        pairings = [(namespace, ""), ("", namespace), (namespace, namespace)]
        orders = []
        for po, dc in pairings:
            payload = dict(fields, po=po, dc=dc, request_id=str(uuid4()))
            saved = check(request_api(accountant, "POST", "/work-orders", json=payload), 201)
            assert (
                check(request_api(accountant, "POST", "/work-orders", json=payload), 201) == saved
            )
            view = check(request_api(accountant, "GET", "/work-orders/" + saved["id"]), 200)
            assert (view["po"], view["dc"]) == (po, dc)
            orders.append(saved)
        assert len({o["number"] for o in orders}) == 3
        assert {
            o["recordId"] for o in check(request_api(accountant, "GET", "/work-orders"), 200)
        } == {o["id"] for o in orders}
        order, fault_order, _ = orders
        path = "/work-orders/" + order["id"]
        edit = dict(
            fields,
            po=namespace,
            dc="",
            project=namespace + "-edited",
            request_id=str(uuid4()),
            expected_version=order["version"],
        )
        check(request_api(unrelated, "GET", path), 404)
        check(request_api(unrelated, "PATCH", path, json=edit), 403)
        latest = check(request_api(accountant, "PATCH", path, json=edit), 200)
        assert check(request_api(accountant, "GET", path), 200)["project"] == edit["project"]
        payload = dict(
            recipient_id=designer_id,
            expected_version=latest["version"],
            request_id=str(uuid4()),
            note=namespace,
        )
        before = order_snapshot(connection, order["id"])
        for actor, overrides, status in [
            (accountant, {"recipient_id": inactive_id}, 422),
            (accountant, {"recipient_id": unrelated_id}, 422),
            (unrelated, {}, 403),
            (accountant, {"expected_version": order["version"]}, 409),
        ]:
            check(request_api(actor, "POST", path + "/forward", json=payload | overrides), status)
        check(request_api(accountant, "POST", path + "/forward", json=payload, csrf=False), 403)
        check(
            request_api(
                accountant,
                "POST",
                path + "/actions",
                json=payload | {"type": "forward", "to": "Supervisor"},
            ),
            409,
        )
        assert order_snapshot(connection, order["id"]) == before
        success = check(request_api(accountant, "POST", path + "/forward", json=payload), 200)
        assert (
            check(request_api(accountant, "POST", path + "/forward", json=payload), 200) == success
        )
        check(
            request_api(accountant, "POST", path + "/forward", json=payload | {"note": "changed"}),
            409,
        )
        inbox = check(request_api(designer, "GET", "/workspace"), 200)
        assert [o["recordId"] for o in inbox["orders"]] == [order["id"]]
        received = check(request_api(designer, "GET", path), 200)
        assert received["ownerId"] == designer_id and received["stage"] == "Designer"
        assert [a["employeeId"] for a in received["assignments"] if not a.get("endedAt")] == [
            designer_id
        ]
        assert len(received["transfers"]) == 1
        transfer = received["transfers"][0]
        assert (transfer["actorId"], transfer["recipientId"], transfer["remarks"]) == (
            accountant_id,
            designer_id,
            namespace,
        )
        audit = order_snapshot(connection, order["id"])[3]
        assert [row[1] for row in audit].count("work_order.forward") == 1
        check(request_api(designer, "GET", "/audit-events"), 403)
        check(
            request_api(
                designer, "POST", path + "/files?filename=fixture.step", content=b"fixture"
            ),
            409,
        )
        check(request_api(designer, "GET", path + "/files/" + str(uuid4())), 409)
        check(
            request_api(
                designer,
                "POST",
                path + "/actions",
                json={
                    "type": "review",
                    "request_id": str(uuid4()),
                    "expected_version": success["version"],
                    "revision_id": str(uuid4()),
                    "approve": True,
                },
            ),
            409,
        )

        def fault_after_flush(session):
            if any(
                isinstance(row, AuditEvent)
                and row.action == "work_order.forward"
                and row.target_id == fault_order["id"]
                for row in session.new
            ):
                session.flush()
                session.execute(text("SELECT 1 / 0"))

        saved = order_snapshot(connection, fault_order["id"])
        event.listen(app.state.session_factory, "before_commit", fault_after_flush)
        try:
            check(
                request_api(
                    accountant,
                    "POST",
                    "/work-orders/" + fault_order["id"] + "/forward",
                    json=payload
                    | {"request_id": str(uuid4()), "expected_version": fault_order["version"]},
                ),
                503,
            )
        finally:
            event.remove(app.state.session_factory, "before_commit", fault_after_flush)
        assert order_snapshot(connection, fault_order["id"]) == saved
        check(request_api(designer, "POST", "/auth/logout"), 204)
        check(request_api(designer, "GET", "/auth/me"), 401)


def test_runtime_permissions(isolated_app):
    _, connection, _ = isolated_app
    for statement in (
        "UPDATE cris_auth.audit_events SET action=action WHERE false",
        "DELETE FROM cris_auth.audit_events WHERE false",
        "CREATE TABLE public.intake_permission_probe (id int)",
        "CREATE TABLE cris_erp.intake_permission_probe (id int)",
    ):
        with pytest.raises(DBAPIError) as error, connection.begin_nested():
            connection.exec_driver_sql(statement)
        assert getattr(error.value.orig, "sqlstate", None) == "42501"
    assert not connection.exec_driver_sql(
        "SELECT has_table_privilege(current_user,'cris_auth.audit_events','TRUNCATE')"
    ).scalar_one()
    assert not connection.exec_driver_sql(
        "SELECT EXISTS(SELECT FROM pg_database WHERE datallowconn AND datname<>current_database() "
        "AND has_database_privilege(current_user,oid,'CONNECT'))"
    ).scalar_one()


def test_previous_handoff_survives_fresh_process(operator_files, request):
    if not os.environ.get("CRIS_TEST_RESTART_FIXTURE"):
        pytest.skip("Requires an operator-selected, previously committed fictional handoff")
    fixture = private_path("CRIS_TEST_RESTART_FIXTURE")
    if os.environ.get("CRIS_TEST_RESTART_CHILD") != "1":
        environment = {**os.environ, "CRIS_TEST_RESTART_CHILD": "1"}
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                f"{__file__}::test_previous_handoff_survives_fresh_process",
            ],
            env=environment,
            capture_output=True,
            check=False,
            timeout=45,
        )
        assert result.returncode == 0, "Fresh-process verification failed"
        return
    app, connection, admin_credentials = request.getfixturevalue("isolated_app")
    data = json.loads(fixture.read_text())
    assert data["identity"]["email"] == "designer@cris-fixtures.example.test"
    with TestClient(app, base_url=ORIGIN) as designer, TestClient(app, base_url=ORIGIN) as admin:
        sign_in(designer, data["identity"])
        work_order = check(request_api(designer, "GET", "/work-orders/" + data["order_id"]), 200)
        assert work_order["ownerId"] == data["designer_id"] and work_order["stage"] == "Designer"
        assignments = [item for item in work_order["assignments"] if not item.get("endedAt")]
        assert [item["employeeId"] for item in assignments] == [data["designer_id"]]
        assert len(work_order["transfers"]) == 1
        assert work_order["transfers"][0]["remarks"] == "Fictional drawing brief"
        sign_in(admin, admin_credentials)
        events = order_snapshot(connection, data["order_id"])[3]
        assert sum(row[1] == "work_order.forward" for row in events) == 1
        check(request_api(admin, "GET", "/audit-events"), 200)
