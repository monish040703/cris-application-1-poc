"""Opt-in committed workflow rehearsal using run-owned PostgreSQL fixtures."""

import hashlib
import json
import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from test_intake_postgres import ORIGIN, check, order_snapshot, private_path, request_api, sign_in

from app.audit import AuditEvent
from app.auth.models import User
from app.auth.passwords import hash_password
from app.auth.sessions import utcnow
from app.concurrency_target import MIGRATOR, REVISION, RUN_ID, RUNTIME, TARGET, verify_rehearsal
from app.config import Settings
from app.rbac.models import Role, UserRole
from app.workflow import procurement
from app.workflow.models import DrawingFile

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CRIS_RUN_PROCUREMENT_POSTGRES") != "1",
        reason="Dedicated Procurement PostgreSQL opt-in required",
    ),
]


def target_url(role):
    host, port, database = TARGET
    return URL.create("postgresql+psycopg", username=role, host=host, port=port, database=database)


def runtime_app(create_app):
    app = create_app(
        Settings(
            _env_file=None,
            app_env="test",
            database_url=str(target_url(RUNTIME)),
            public_app_origin=ORIGIN,
            auth_throttle_hmac_key=secrets.token_urlsafe(48),
            db_pool_size=1,
        )
    )
    engine = app.state.session_factory.kw["bind"]

    @event.listens_for(engine, "engine_connect")
    def verify_checkout(connection):
        with connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_rehearsal(connection, RUNTIME)

    return app


def verify_revision(connection, revision=REVISION):
    rows = connection.exec_driver_sql("SELECT version_num FROM cris_auth.alembic_version")
    if rows.scalars().all() != [revision]:
        raise RuntimeError(f"Rehearsal requires exact revision {revision}")


def existing_records(engine, baseline=None, *, revision=REVISION, tables=None):
    results = {}
    with engine.begin() as connection:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        verify_rehearsal(connection, MIGRATOR)
        verify_revision(connection, revision)
        tables = tables or ("cris_auth.users", "cris_erp.work_orders", "cris_auth.audit_events")
        for table in tables:
            keys = {
                "cris_erp.mutation_receipts": "actor_id::text || ':' || request_id::text",
                "cris_erp.fitter_allocations": "order_id",
                "cris_erp.work_order_closures": "order_id",
            }
            key = keys.get(table, "id")
            sql = f"SELECT {key}, md5(to_jsonb(row)::text) FROM {table} AS row"
            params = ()
            if baseline is not None:
                sql += f" WHERE ({key}) = ANY(%s)"
                params = (list(baseline[table]),)
            results[table] = dict(connection.exec_driver_sql(sql, params).all())
    return results


def ensure_preserved(engine, baseline, *, revision=REVISION):
    assert (
        existing_records(engine, baseline, revision=revision, tables=tuple(baseline)) == baseline
    ), "Existing fixture records changed"


def create_actor(app, prefix, name, role_key, *, active=True):
    password = secrets.token_urlsafe(36)
    email = f"{prefix}-{name}@example.test"
    with app.state.session_factory() as db:
        role = db.scalar(select(Role).where(Role.key == role_key, Role.active.is_(True)))
        assert role is not None
        now = utcnow()
        actor = User(
            id=uuid4(),
            normalized_email=email,
            display_name=f"Procurement rehearsal {name}",
            password_hash=hash_password(password),
            active=active,
            must_change_password=False,
            auth_version=1,
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(actor)
        db.flush()
        db.add(UserRole(user_id=actor.id, role_id=role.id, assigned_by=None, assigned_at=now))
        actor_id = str(actor.id)
        db.commit()
    return actor_id, {"email": email, "password": password}


def mutate(client, path, version, status=200, **fields):
    payload = dict(expected_version=version, request_id=str(uuid4()), **fields)
    return check(request_api(client, "POST", path, json=payload), status)


def snapshot(app, order_id):
    with app.state.session_factory.kw["bind"].connect() as connection:
        return order_snapshot(connection, order_id)


def create_and_forward(accountant, designer_id, prefix, *, intake_dc=""):
    created = check(
        request_api(
            accountant,
            "POST",
            "/work-orders",
            json={
                "project": prefix,
                "po": prefix,
                "dc": intake_dc,
                "projectType": "Fabrication",
                "quantity": "1",
                "unit": "pieces",
                "start": "2026-11-25",
                "due": "2026-11-26",
                "priority": "Regular",
                "request_id": str(uuid4()),
            },
        ),
        201,
    )
    path = "/work-orders/" + created["id"]
    return mutate(accountant, path + "/forward", created["version"], recipient_id=designer_id)


def committed_fixture_file(
    migrator, order_id, designer_id, payload, fixture_id, *, revision=REVISION
):
    with Session(migrator) as db:
        verify_rehearsal(db.connection(), MIGRATOR)
        verify_revision(db.connection(), revision)
        db.add(
            DrawingFile(
                id=fixture_id,
                order_id=order_id,
                uploaded_by=designer_id,
                name="fictional.dxf",
                size=len(payload),
                content_type="application/dxf",
                sha256=hashlib.sha256(payload).digest(),
                at=utcnow(),
            )
        )
        db.commit()


def prepare_production(clients, ids, order, fixture_id, monkeypatch, payload):
    path = "/work-orders/" + order["id"]
    submit, review, forward = (
        path + "/drawings/submit",
        path + "/drawings/review",
        path + "/forward",
    )
    designer, md = clients["designer"], clients["md"]
    version = order["version"]
    stage = dict(to="Production", recipient_id=ids["production"])
    assert check(request_api(designer, "GET", path), 200)["stage"] == "Designer"
    mutate(md, forward, version, 409, **stage)
    drawing = dict(file_ids=[str(fixture_id)], recipient_id=ids["md"])
    mutate(designer, submit, version, 409, **drawing)

    def verify_file(file, _db):
        return (
            file.id == fixture_id
            and str(file.order_id) == order["id"]
            and file.size == len(payload)
            and file.sha256 == hashlib.sha256(payload).digest()
        )

    with monkeypatch.context() as fixture:
        fixture.setattr(procurement, "storage_verified", verify_file)
        mutate(designer, submit, version, 409, **(drawing | {"file_ids": [str(uuid4())]}))
        order = mutate(designer, submit, version, **drawing)
        detail = check(request_api(md, "GET", path), 200)
        assert detail["stage"] == "MD"
        revision = detail["revisions"][0]
        assert revision["submittedBy"] == ids["designer"]
        assert revision["files"][0]["id"] == str(fixture_id)
        revision_id = revision["id"]
        decision = dict(type="review", revision_id=revision_id)
        mutate(designer, review, order["version"], 403, approve=True, **decision)
        held = mutate(md, review, order["version"], approve=False, **decision)
        mutate(md, forward, held["version"], 409, **stage)
        approved = mutate(md, review, held["version"], approve=True, **decision)
    mutate(md, forward, approved["version"], 409, **stage)
    with monkeypatch.context() as fixture:
        fixture.setattr(procurement, "storage_verified", verify_file)
        return mutate(md, forward, approved["version"], **stage)


def race_forward(clients, ids, order):
    path = "/work-orders/" + order["id"] + "/forward"
    data = dict(expected_version=order["version"], to="Procurement", recipient_id=ids["buyer"])
    payloads = [data | {"request_id": str(uuid4())} for _ in range(2)]
    gate = Barrier(2)

    def send(client, payload):
        gate.wait(timeout=5)
        return request_api(client, "POST", path, json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(send, clients[name], payload)
            for name, payload in zip(("production", "competitor"), payloads, strict=True)
        ]
        results = [job.result(timeout=20) for job in jobs]
    codes = [result.status_code for result in results]
    assert sorted(codes) == [200, 409]
    index = codes.index(200)
    return path, results[index].json(), payloads[index]


def verify_restart(order_id, account):
    program = """
import json, sys
from fastapi.testclient import TestClient
from app import config
from app.concurrency_target import RUNTIME
from test_procurement_postgres import ORIGIN, check, request_api, runtime_app, sign_in, target_url
config.load_settings = lambda: config.Settings(
    _env_file=None, app_env="test", database_url=str(target_url(RUNTIME))
)
from app.main import create_app
data = json.load(sys.stdin)
with TestClient(runtime_app(create_app), base_url=ORIGIN) as client:
    sign_in(client, data['account'])
    path = '/work-orders/' + data['id']
    order = check(request_api(client, 'GET', path), 200)
    assert order['stage'] == 'Production' and order['procurementStatus'] == 'Completed'
    history = check(request_api(client, 'GET', path + '/history'), 200)
    assert any(e['action'] == 'work_order.procurement_completed' for e in history['events'])
"""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((".", "tests")), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-c", program],
        input=json.dumps({"id": order_id, "account": account}),
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, "Fresh FastAPI process failed to read committed workflow"


def test_committed_procurement(main_module, monkeypatch):
    if os.getenv("CRIS_CONCURRENCY_RUN_ID") != RUN_ID:
        pytest.fail("Exact Procurement rehearsal marker required")
    for name in ("PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PGHOSTADDR", TARGET[0])
    monkeypatch.setenv("PGCONNECT_TIMEOUT", "4")
    monkeypatch.setenv("PGPASSFILE", str(private_path("CRIS_CONCURRENCY_RUNTIME_PASSFILE")))
    migrator = create_engine(
        target_url(MIGRATOR),
        hide_parameters=True,
        connect_args={"passfile": str(private_path("CRIS_CONCURRENCY_MIGRATOR_PASSFILE"))},
    )
    with ExitStack() as stack:
        stack.callback(migrator.dispose)
        with migrator.begin() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            verify_rehearsal(conn, MIGRATOR)
            verify_revision(conn)
        stack.callback(ensure_preserved, migrator, existing_records(migrator))
        apps = [runtime_app(main_module.create_app) for _ in range(2)]
        engines = [app.state.session_factory.kw["bind"] for app in apps]
        for engine in engines:
            stack.callback(engine.dispose)
        with engines[0].connect() as left, engines[1].connect() as right:
            assert left.exec_driver_sql("SELECT pg_backend_pid()").scalar_one() != (
                right.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            )
            assert left.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "off"
            assert not any(
                left.exec_driver_sql(
                    "SELECT has_database_privilege(current_user,current_database(),'CREATE,TEMP'),"
                    " has_schema_privilege(current_user,'cris_auth','CREATE'),"
                    " has_schema_privilege(current_user,'cris_erp','CREATE'),"
                    " has_table_privilege(current_user,'cris_auth.audit_events',"
                    " 'UPDATE,DELETE,TRUNCATE'),"
                    " has_any_column_privilege(current_user,'cris_auth.audit_events','UPDATE')"
                ).one()
            )
        prefix = f"race-{RUN_ID}-procurement-{uuid4().hex[:12]}"
        roles = dict(
            accountant="accountant",
            designer="designer",
            md="admin",
            production="production",
            buyer="procurement",
            outsider="procurement",
            inactive="procurement",
        )
        ids, accounts, clients = {}, {}, {}
        for name, role in roles.items():
            ids[name], accounts[name] = create_actor(
                apps[0],
                prefix,
                name,
                role,
                active=name != "inactive",
            )
            if name != "inactive":
                clients[name] = stack.enter_context(TestClient(apps[0], base_url=ORIGIN))
                sign_in(clients[name], accounts[name])
        clients["competitor"] = stack.enter_context(TestClient(apps[1], base_url=ORIGIN))
        sign_in(clients["competitor"], accounts["production"])
        intake = create_and_forward(clients["accountant"], ids["designer"], prefix)
        order_id = intake["id"]
        path = "/work-orders/" + order_id
        row, assignments, transfers, _, _ = snapshot(apps[0], order_id)
        assert str(row[0][0]) == ids["designer"] and len(assignments) == 2 and len(transfers) == 1
        file_id, payload = uuid4(), prefix.encode()
        committed_fixture_file(migrator, order_id, ids["designer"], payload, file_id)
        order = prepare_production(clients, ids, intake, file_id, monkeypatch, payload)
        for recipient_id in (ids["designer"], ids["inactive"]):
            mutate(
                clients["production"],
                path + "/forward",
                order["version"],
                422,
                to="Procurement",
                recipient_id=recipient_id,
            )
        prior = snapshot(apps[0], order_id)
        route, moved, winner = race_forward(clients, ids, order)
        forwarded = snapshot(apps[0], order_id)
        row, assignments, transfers, audits, receipts = forwarded
        assert str(row[0][0]) == ids["buyer"] and row[0][1] == "Procurement"
        assert [str(user) for user, _, ended in assignments if ended is None] == [ids["buyer"]]
        assert len(assignments) == len(prior[1]) + 1 and len(transfers) == len(prior[2]) + 1
        assert len(receipts) == len(prior[4]) + 1 and len(audits) == len(prior[3]) + 1
        assert any(str(r[0]) == winner["request_id"] for r in receipts)
        assert any(
            d.get("category") == "PROCUREMENT" and d.get("stage") == "Procurement"
            for _, _, d in audits
        )
        check(request_api(clients["production"], "POST", route, json=winner), 200)
        check(
            request_api(clients["production"], "POST", route, json=winner | {"note": "changed"}),
            409,
        )
        check(
            request_api(
                clients["production"], "POST", route, json=winner | {"request_id": str(uuid4())}
            ),
            409,
        )
        assert snapshot(apps[0], order_id) == forwarded
        for name, queue in (("production", "production"), ("buyer", "procurement")):
            assert order_id in {
                row["recordId"]
                for row in check(request_api(clients[name], "GET", f"/{queue}/work-orders"), 200)
            }
        assert order_id not in {
            row["recordId"]
            for row in check(
                request_api(clients["outsider"], "GET", "/procurement/work-orders"), 200
            )
        }
        check(request_api(clients["outsider"], "GET", path), 404)
        mutate(clients["buyer"], route, moved["version"], 403, to="QC", recipient_id=ids["md"])

        def fail_after_flush(db):
            if any(
                isinstance(row, AuditEvent)
                and row.target_id == order_id
                and row.action == "work_order.procurement_completed"
                for row in db.new
            ):
                db.flush()
                db.execute(text("SELECT 1 / 0"))

        factory = apps[0].state.session_factory
        event.listen(factory, "before_commit", fail_after_flush)
        complete = path + "/procurement/complete"
        try:
            mutate(clients["buyer"], complete, moved["version"], 503)
        finally:
            event.remove(factory, "before_commit", fail_after_flush)
        assert snapshot(apps[1], order_id) == forwarded
        mutate(clients["buyer"], complete, moved["version"])
        finished = snapshot(apps[1], order_id)
        assert [str(user) for user, _, ended in finished[1] if ended is None] == [ids["production"]]
        assert len(finished[2]) == len(forwarded[2]) + 1
        assert len(finished[3]) == len(forwarded[3]) + 1
        assert len(finished[4]) == len(forwarded[4]) + 1
        with engines[1].connect() as conn:
            owner, actor, at = conn.exec_driver_sql(
                "SELECT production_owner_id, procurement_completed_by, procurement_completed_at"
                " FROM cris_erp.work_orders WHERE id = %s",
                (order_id,),
            ).one()
            assert str(owner) == ids["production"] and str(actor) == ids["buyer"] and at
        history = check(request_api(clients["production"], "GET", path + "/history"), 200)
        assert {"DRAWING", "PRODUCTION", "PROCUREMENT"} <= {
            e["category"] for e in history["events"]
        }
        verify_restart(order_id, accounts["production"])
