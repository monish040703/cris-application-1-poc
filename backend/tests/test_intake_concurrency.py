"""Exercise competing real commits on the dedicated disposable database only."""

import json
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.engine import URL
from test_intake_postgres import (
    ORIGIN,
    add_account,
    check,
    order_snapshot,
    private_path,
    request_api,
    sign_in,
)

from app.concurrency_target import (
    IDENTITY_SQL,
    MIGRATOR,
    REVISION,
    RUNTIME,
    TARGET,
    marker,
    verify_identity,
)
from app.config import Settings
from app.provision import bootstrap

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CRIS_RUN_INTAKE_CONCURRENCY") != "1",
        reason="Dedicated disposable PostgreSQL concurrency opt-in required",
    ),
]


def test_competing_forward_commits(main_module, monkeypatch):
    host, port, database = TARGET
    provision_id = os.environ.get("CRIS_CONCURRENCY_RUN_ID", "")
    run_marker = marker(provision_id)
    prefix = f"race-{provision_id}-"
    fixture = prefix + uuid4().hex[:12]
    for name in ("PGPASSWORD", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PGHOSTADDR", host)
    runtime_pass = private_path("CRIS_CONCURRENCY_RUNTIME_PASSFILE")
    migrator_pass = private_path("CRIS_CONCURRENCY_MIGRATOR_PASSFILE")
    login = json.loads(private_path("CRIS_CONCURRENCY_ADMIN_FILE").read_text())
    if login["email"] != f"{prefix}admin@example.test":
        pytest.fail("Admin fixture must belong to the provisioned database marker")
    with psycopg.connect(
        host=host,
        hostaddr=host,
        port=port,
        dbname=database,
        user=MIGRATOR,
        passfile=str(migrator_pass),
        connect_timeout=4,
        options="-c default_transaction_read_only=on -c statement_timeout=5000",
    ) as conn:
        verify_identity(conn.execute(IDENTITY_SQL).fetchone(), MIGRATOR, run_marker)
        assert conn.execute("SELECT version_num FROM cris_auth.alembic_version").fetchall() == [
            (REVISION,)
        ]

    monkeypatch.setenv("PGPASSFILE", str(runtime_pass))
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=str(
            URL.create(
                "postgresql+psycopg",
                username=RUNTIME,
                host=host,
                port=port,
                database=database,
            )
        ),
        public_app_origin=ORIGIN,
        auth_throttle_hmac_key=secrets.token_urlsafe(48),
        db_pool_size=1,
    )
    apps = [main_module.create_app(settings) for _ in range(2)]
    engines = [app.state.session_factory.kw["bind"] for app in apps]
    for engine in engines:

        @event.listens_for(engine, "engine_connect")
        def guarded_checkout(connection):
            with connection.begin():
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                verify_identity(connection.exec_driver_sql(IDENTITY_SQL).one(), RUNTIME, run_marker)

    with engines[0].connect() as first, engines[1].connect() as second:
        assert first.exec_driver_sql("SELECT pg_backend_pid()").scalar_one() != (
            second.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
        )
        assert first.exec_driver_sql("SHOW transaction_read_only").scalar_one() == "off"
        assert not first.exec_driver_sql(
            "SELECT EXISTS (SELECT FROM cris_auth.users WHERE NOT starts_with(normalized_email,%s))"
            " OR EXISTS (SELECT FROM cris_erp.work_orders WHERE NOT starts_with(project,%s))",
            (prefix, prefix),
        ).scalar_one()
        assert not any(
            first.exec_driver_sql(
                "SELECT has_database_privilege(current_user,current_database(),'CREATE,TEMP'),"
                " has_schema_privilege(current_user,'cris_erp','CREATE'),"
                " has_schema_privilege(current_user,'cris_auth','CREATE'),"
                " has_table_privilege(current_user,'cris_auth.audit_events',"
                " 'UPDATE,DELETE,TRUNCATE'),"
                " has_any_column_privilege(current_user,'cris_auth.audit_events','UPDATE')"
            ).one()
        )
        admin_state = first.exec_driver_sql(
            "SELECT must_change_password FROM cris_auth.users WHERE normalized_email=%s",
            (login["email"],),
        ).first()
    with ExitStack() as stack:
        admin, accountant, competitor, designer = [
            stack.enter_context(TestClient(apps[index], base_url=ORIGIN)) for index in (0, 0, 1, 0)
        ]
        if admin_state is None:
            with apps[0].state.session_factory() as session:
                bootstrap(
                    session, login["email"], "Disposable race Administrator", login["initial"]
                )
        if admin_state is None or admin_state[0]:
            sign_in(admin, {"email": login["email"], "password": login["initial"]})
            check(
                request_api(
                    admin,
                    "POST",
                    "/auth/change-password",
                    json={
                        "password": login["initial"],
                        "new_password": login["password"],
                    },
                ),
                204,
            )
        sign_in(admin, {"email": login["email"], "password": login["password"]})
        roles = {r["key"]: r["id"] for r in check(request_api(admin, "GET", "/roles"), 200)}
        account = {}
        accountant_id = add_account(
            admin, accountant, roles["accountant"], fixture, "accountant", credentials=account
        )
        designer_id = add_account(admin, designer, roles["designer"], fixture, "designer")
        sign_in(competitor, account)
        created = check(
            request_api(
                accountant,
                "POST",
                "/work-orders",
                json={
                    "project": fixture,
                    "po": fixture,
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
        path = "/work-orders/" + created["id"] + "/forward"
        contenders = [
            dict(
                expected_version=created["version"],
                request_id=str(uuid4()),
                recipient_id=designer_id,
                note=f"{fixture}-{index}",
            )
            for index in range(2)
        ]
        gate = Barrier(2)

        def forward(client, payload):
            gate.wait(timeout=5)
            return request_api(client, "POST", path, json=payload).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(forward, client, payload)
                for client, payload in zip((accountant, competitor), contenders, strict=True)
            ]
            codes = [job.result(timeout=15) for job in jobs]
        assert sorted(codes) == [200, 409]
        winner = contenders[codes.index(200)]
        with engines[0].connect() as conn:
            before = order_snapshot(conn, created["id"])
        row, assignments, transfers, audits, receipts = before
        assert [(str(owner), stage, version) for owner, stage, version in row] == [
            (designer_id, "Designer", created["version"] + 1)
        ]
        assert [(str(user), stage) for user, stage, ended in assignments if ended is None] == [
            (designer_id, "Designer")
        ]
        assert len(assignments) == 2
        assert [(str(a), str(r), n) for a, r, n in transfers] == [
            (accountant_id, designer_id, winner["note"])
        ]
        assert [
            (str(a), details["recipient_id"])
            for a, action, details in audits
            if action == "work_order.forward"
        ] == [(accountant_id, designer_id)]
        assert len(receipts) == 2
        forwarding_ids = {payload["request_id"] for payload in contenders}
        assert [str(receipt[0]) for receipt in receipts if str(receipt[0]) in forwarding_ids] == [
            winner["request_id"]
        ]
        check(request_api(accountant, "POST", path, json=winner), 200)
        check(request_api(accountant, "POST", path, json=winner | {"note": "changed"}), 409)
        check(
            request_api(accountant, "POST", path, json=winner | {"request_id": str(uuid4())}), 409
        )
        with engines[0].connect() as conn:
            assert order_snapshot(conn, created["id"]) == before
