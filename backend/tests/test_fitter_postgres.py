"""Committed Fitter workflow checks, enabled only on the exact 0005 rehearsal target."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from test_intake_postgres import ORIGIN, check, order_snapshot, private_path, request_api, sign_in
from test_procurement_postgres import (
    committed_fixture_file,
    create_actor,
    create_and_forward,
    ensure_preserved,
    existing_records,
    mutate,
    prepare_production,
    runtime_app,
    target_url,
)

from app.audit import AuditEvent
from app.auth.sessions import utcnow
from app.concurrency_target import FITTER_REVISION, MIGRATOR, RUN_ID, TARGET
from app.workflow import fitter

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CRIS_RUN_FITTER_POSTGRES") != "1",
        reason="Dedicated Fitter PostgreSQL opt-in required",
    ),
]

HISTORY_TABLES = (
    "cris_auth.users",
    "cris_erp.work_orders",
    "cris_erp.assignments",
    "cris_erp.transfers",
    "cris_auth.audit_events",
    "cris_erp.mutation_receipts",
)


def fitter_path(order):
    return f"/work-orders/{order['id']}/fitter"


def timer(client, order, action, status=200):
    return mutate(client, fitter_path(order) + "/timer", order["version"], status, type=action)


def entries(client, *, production=False):
    path = "/production/fitter-work-orders" if production else "/fitter/work-orders"
    return {row["recordId"]: row for row in check(request_api(client, "GET", path), 200)}


def status(client, order, expected, elapsed, running):
    row = entries(client)[order["id"]]
    assert row["fitter"]["status"] == expected
    assert row["fitter"]["elapsedSeconds"] == elapsed
    assert row["fitter"]["running"] is running
    return {"id": order["id"], "version": row["version"]}


def orders_snapshot(engine, *orders):
    with engine.connect() as conn:
        return [
            (
                order_snapshot(conn, order["id"]),
                *[
                    conn.execute(text(query), {"id": order["id"]}).all()
                    for query in (
                        "SELECT * FROM cris_erp.fitter_allocations WHERE order_id=:id",
                        "SELECT * FROM cris_erp.fitter_sessions WHERE order_id=:id ORDER BY id",
                        "SELECT * FROM cris_erp.labour_entries WHERE order_id=:id ORDER BY id",
                    )
                ],
            )
            for order in orders
        ]


def start_race(clients, orders):
    gate = Barrier(2)
    commands = [
        {"type": "start", "expected_version": order["version"], "request_id": str(uuid4())}
        for order in orders
    ]

    def send(client, order, command):
        gate.wait(timeout=5)
        return request_api(client, "POST", fitter_path(order) + "/timer", json=command)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(send, client, order, command)
            for client, order, command in zip(clients, orders, commands, strict=True)
        ]
        responses = [job.result(timeout=20) for job in jobs]
    return responses, commands


def return_from_procurement(
    clients,
    ids,
    migrator,
    monkeypatch,
    project,
    *,
    revision=FITTER_REVISION,
    intake_dc="",
):
    intake = create_and_forward(
        clients["accountant"], ids["designer"], project, intake_dc=intake_dc
    )
    fixture_id, data = uuid4(), project.encode()
    committed_fixture_file(
        migrator, intake["id"], ids["designer"], data, fixture_id, revision=revision
    )
    order = prepare_production(clients, ids, intake, fixture_id, monkeypatch, data)
    path = f"/work-orders/{order['id']}"
    procure = mutate(
        clients["production"],
        path + "/forward",
        order["version"],
        to="Procurement",
        recipient_id=ids["buyer"],
    )
    queue = check(request_api(clients["buyer"], "GET", "/procurement/work-orders"), 200)
    assert procure["id"] in {row["recordId"] for row in queue}
    return mutate(clients["buyer"], path + "/procurement/complete", procure["version"])


def verify_restart(order_id, account, expected_seconds):
    program = """
import json, sys
from app import config
from app.concurrency_target import RUNTIME
from fastapi.testclient import TestClient
from test_procurement_postgres import ORIGIN, check, request_api, runtime_app, sign_in, target_url
data = json.load(sys.stdin)
config.load_settings = lambda: config.Settings(
    _env_file=None, app_env="test", database_url=str(target_url(RUNTIME))
)
from app.main import create_app
with TestClient(runtime_app(create_app), base_url=ORIGIN) as client:
    sign_in(client, data["account"])
    orders = check(request_api(client, "GET", "/production/fitter-work-orders"), 200)
    order = next(row for row in orders if row["recordId"] == data["id"])
    assert order["stage"] == "Production"
    tracking = order["fitter"]
    assert tracking["status"] == "Completed" and not tracking["running"]
    assert tracking["elapsedSeconds"] == data["elapsed"]
"""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((".", "tests")), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-c", program],
        input=json.dumps({"id": order_id, "account": account, "elapsed": expected_seconds}),
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, "Fresh FastAPI process failed to read committed Fitter data"


def verify_runtime(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        security = conn.exec_driver_sql(
            "SELECT has_database_privilege(current_user,current_database(),'CREATE,TEMP'),"
            " EXISTS (SELECT FROM pg_namespace "
            " WHERE has_schema_privilege(current_user,oid,'CREATE')),"
            " has_table_privilege(current_user,'cris_auth.audit_events','UPDATE,DELETE,TRUNCATE'),"
            " has_any_column_privilege(current_user,'cris_auth.audit_events','UPDATE'),"
            " EXISTS (SELECT FROM pg_database WHERE datallowconn AND datname<>current_database()"
            " AND has_database_privilege(current_user,oid,'CONNECT'))"
        ).one()
        assert not any(security)


def exercise_holds(clients, team, order, seconds):
    hold_path = fitter_path(order) + "/hold"
    pending = timer(team, order, "request_hold")
    status(team, pending, "Hold Approval Pending", seconds, False)
    timer(team, pending, "resume", 409)
    mutate(clients["other_production"], hold_path, pending["version"], 404, approve=True)
    mutate(team, hold_path, pending["version"], 403, approve=True)
    approved = mutate(clients["production"], hold_path, pending["version"], approve=True)
    status(team, approved, "On Hold — Approved", seconds, False)
    resumed = timer(team, approved, "resume")
    pending = timer(team, resumed, "request_hold")
    rejected = mutate(clients["md"], hold_path, pending["version"], approve=False)
    status(team, rejected, "Hold Rejected", seconds, False)
    path = fitter_path(rejected) + "/timer"
    payload = dict(type="resume", request_id=str(uuid4()), expected_version=rejected["version"])
    resumed = check(request_api(team, "POST", path, json=payload), 200)
    assert check(request_api(team, "POST", path, json=payload), 200) == resumed
    return resumed


def verify_completed(clients, accounts, engine, completed, original_production, elapsed):
    with engine.connect() as conn:
        row, assignments, transfers, audit, receipts = order_snapshot(conn, completed["id"])
        assert str(row[0][0]) == original_production and row[0][1] == "Production"
        assert [(str(actor), stage) for actor, stage, at in assignments if at is None] == [
            (original_production, "Production")
        ]
        assert len(assignments) == 8 and len(transfers) == 7
        stages = conn.execute(
            text("SELECT from_stage, to_stage FROM cris_erp.transfers WHERE order_id=:id"),
            {"id": completed["id"]},
        ).all()
        assert sorted(stages) == sorted(
            [
                ("Accounts", "Designer"),
                ("Designer", "MD"),
                ("MD", "Production"),
                ("Production", "Procurement"),
                ("Procurement", "Production"),
                ("Production", "Fitter"),
                ("Fitter", "Production"),
            ]
        )
        expected = {
            "fitter.allocated": "PRODUCTION",
            "fitter.timer_started": "FITTER TIMER",
            "fitter.timer_switched": "FITTER TIMER",
            "fitter.timer_resumed": "FITTER TIMER",
            "fitter.hold_requested": "HOLD",
            "fitter.hold_approved": "HOLD",
            "fitter.hold_rejected": "HOLD",
            "fitter.labour_recorded": "LABOUR",
            "fitter.completed": "PRODUCTION",
        }
        categories = {action: details.get("category") for _, action, details in audit}
        assert all(categories[action] == category for action, category in expected.items())
        assert sum(action == "fitter.completed" for _, action, _ in audit) == 1
        assert receipts
    assert completed["id"] not in entries(clients["team"])
    verify_restart(completed["id"], accounts["production"], elapsed)


def test_committed_fitter_workflow(main_module, monkeypatch):
    if os.getenv("CRIS_CONCURRENCY_RUN_ID") != RUN_ID:
        pytest.fail("Exact Fitter rehearsal marker required")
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
        baseline = existing_records(migrator, revision=FITTER_REVISION, tables=HISTORY_TABLES)
        stack.callback(ensure_preserved, migrator, baseline, revision=FITTER_REVISION)
        apps = [runtime_app(main_module.create_app) for _ in range(2)]
        engines = [app.state.session_factory.kw["bind"] for app in apps]
        for engine in engines:
            stack.callback(engine.dispose)
            verify_runtime(engine)
        with engines[0].connect() as first, engines[1].connect() as second:
            assert first.exec_driver_sql("SELECT pg_backend_pid()").scalar_one() != (
                second.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            )

        prefix = f"race-{RUN_ID}-fitter-{uuid4().hex[:12]}"
        roles = dict(
            accountant="accountant",
            designer="designer",
            md="admin",
            production="production",
            other_production="production",
            buyer="procurement",
            team="fitter",
            other_team="fitter",
            inactive="fitter",
        )
        accounts, ids, clients = {}, {}, {}
        for name, role in roles.items():
            ids[name], accounts[name] = create_actor(
                apps[0], prefix, name, role, active=name != "inactive"
            )
            if name != "inactive":
                clients[name] = stack.enter_context(TestClient(apps[0], base_url=ORIGIN))
                sign_in(clients[name], accounts[name])
        competitor = stack.enter_context(TestClient(apps[1], base_url=ORIGIN))
        sign_in(competitor, accounts["team"])
        team, production = clients["team"], clients["production"]
        allocated = []
        for tag in ("a", "b", "race-a", "race-b"):
            order = return_from_procurement(clients, ids, migrator, monkeypatch, f"{prefix}-{tag}")
            path = fitter_path(order) + "/allocate"
            assignment = dict(recipient_id=ids["team"], helpers=2)
            if tag == "a":
                mutate(clients["other_production"], path, order["version"], 404, **assignment)
                mutate(production, path, order["version"], 422, **(assignment | {"helpers": -1}))
                mutate(
                    production,
                    path,
                    order["version"],
                    422,
                    **(assignment | {"recipient_id": ids["inactive"]}),
                )
            allocated.append(mutate(production, path, order["version"], **assignment))
        a, b, race_a, race_b = allocated
        for order in allocated:
            assert entries(team)[order["id"]]["fitter"]["helpers"] == 2
            status(team, order, "Not Started", 0, False)
        assert not set(entries(clients["other_team"])) & {order["id"] for order in allocated}
        timer(clients["other_team"], a, "start", 404)
        assert not orders_snapshot(engines[0], *allocated)[0][2]

        with monkeypatch.context() as clock:
            now = utcnow()
            clock.setattr(fitter, "utcnow", lambda: now)
            responses, payloads = start_race((team, competitor), (a, a))
            codes = [response.status_code for response in responses]
            assert sorted(codes) == [200, 409]
            winner = codes.index(200)
            a = responses[winner].json()
            replay = request_api(team, "POST", fitter_path(a) + "/timer", json=payloads[winner])
            check(replay, 200)
            assert len(orders_snapshot(engines[0], a)[0][2]) == 1
            with pytest.raises(IntegrityError) as rejected_open:
                with engines[1].begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO cris_erp.fitter_sessions"
                            " (id, order_id, fitter_id, started_at)"
                            " VALUES (:id, :order, :fitter, :started)"
                        ),
                        dict(id=uuid4(), order=b["id"], fitter=ids["team"], started=now),
                    )
            assert rejected_open.value.orig.sqlstate == "23505"
            assert rejected_open.value.orig.diag.constraint_name == "uq_fitter_sessions_open_fitter"
            assert not orders_snapshot(engines[0], b)[0][2]
            now += timedelta(minutes=20)
            status(team, a, "Active", 1200, True)
            b = timer(team, b, "start")
            a = status(team, a, "Paused — Work Switched", 1200, False)
            now += timedelta(minutes=15)
            status(team, b, "Active", 900, True)
            a = timer(team, a, "resume")
            status(team, a, "Active", 1200, True)
            status(team, b, "Paused — Work Switched", 900, False)
            timer(team, a | {"version": a["version"] - 1}, "request_hold", 409)
            a = exercise_holds(clients, team, a, 1200)
            labour_path = fitter_path(a) + "/labour"
            work = dict(type="hours", person="Fictional helper", date="2026-11-25", hours="1.25")
            mutate(team, labour_path, a["version"], 422, **(work | {"hours": "0"}))
            a = mutate(team, labour_path, a["version"], **work)
            assert any(
                h["person"] == work["person"] and h["hours"] == 1.25
                for h in entries(team)[a["id"]]["hours"]
            )
            now += timedelta(minutes=5)

            def fail_after_flush(db):
                if any(
                    isinstance(row, AuditEvent)
                    and row.target_id == a["id"]
                    and row.action == "fitter.completed"
                    for row in db.new
                ):
                    db.flush()
                    db.execute(text("SELECT 1 / 0"))

            before = orders_snapshot(engines[1], a)
            factory = apps[0].state.session_factory
            event.listen(factory, "before_commit", fail_after_flush)
            try:
                timer(team, a, "complete", 503)
            finally:
                event.remove(factory, "before_commit", fail_after_flush)
            assert orders_snapshot(engines[1], a) == before
            command = dict(type="complete", request_id=str(uuid4()), expected_version=a["version"])
            path = fitter_path(a) + "/timer"
            completed = check(request_api(team, "POST", path, json=command), 200)
            after = orders_snapshot(engines[1], completed)
            check(request_api(team, "POST", path, json=command), 200)
            assert orders_snapshot(engines[1], completed) == after
            assert all(row.ended_at is not None for row in after[0][2])

            responses, _ = start_race((team, competitor), (race_a, race_b))
            assert [response.status_code for response in responses] == [200, 200]
            raced = orders_snapshot(engines[1], race_a, race_b)
            assert sum(row.ended_at is None for _, _, sessions, _ in raced for row in sessions) == 1
            states = entries(team)
            assert {states[order["id"]]["fitter"]["status"] for order in (race_a, race_b)} == {
                "Active",
                "Paused — Work Switched",
            }
            active = next(row for row in states.values() if row["fitter"]["running"])
            timer(team, {"id": active["recordId"], "version": active["version"]}, "request_hold")
        verify_completed(clients, accounts, engines[1], completed, ids["production"], 1500)
