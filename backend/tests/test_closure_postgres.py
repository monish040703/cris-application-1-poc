"""Prepared committed QC/closure workflow tests for the dedicated isolated target."""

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
from test_fitter_postgres import (
    HISTORY_TABLES,
    entries,
    fitter_path,
    orders_snapshot,
    return_from_procurement,
    timer,
    verify_runtime,
)
from test_intake_postgres import ORIGIN, check, private_path, request_api, sign_in
from test_procurement_postgres import (
    create_actor,
    ensure_preserved,
    existing_records,
    mutate,
    runtime_app,
    target_url,
)

from app.audit import AuditEvent
from app.auth.sessions import utcnow
from app.concurrency_target import CLOSURE_REVISION, MIGRATOR, RUN_ID, TARGET
from app.workflow import fitter

INTAKE_DC = "INTAKE-DC"

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("CRIS_RUN_CLOSURE_POSTGRES") != "1", reason="Dedicated closure opt-in required"
    ),
]


def completed_fitter(clients, ids, migrator, monkeypatch, project):
    order = return_from_procurement(
        clients,
        ids,
        migrator,
        monkeypatch,
        project,
        revision=CLOSURE_REVISION,
        intake_dc=INTAKE_DC,
    )
    path = f"/work-orders/{order['id']}"
    mutate(
        clients["production"],
        path + "/forward",
        order["version"],
        409,
        to="Accounts",
        recipient_id=ids["accountant"],
    )
    allocated = mutate(
        clients["production"],
        fitter_path(order) + "/allocate",
        order["version"],
        recipient_id=ids["team"],
        helpers=1,
    )
    team = clients["team"]
    now = utcnow()
    with monkeypatch.context() as clock:
        clock.setattr(fitter, "utcnow", lambda: now)
        started = timer(team, allocated, "start")
        now += timedelta(minutes=3)
        pending = timer(team, started, "request_hold")
        tracking = entries(team)[order["id"]]["fitter"]
        assert tracking["elapsedSeconds"] == 180 and not tracking["running"]
        approved = mutate(
            clients["production"],
            fitter_path(order) + "/hold",
            pending["version"],
            approve=True,
        )
        resumed = timer(team, approved, "resume")
        now += timedelta(minutes=2)
        completed = timer(team, resumed, "complete")
        tracked = entries(clients["production"], production=True)[order["id"]]["fitter"]
        assert tracked["status"] == "Completed" and tracked["elapsedSeconds"] == 300
        return completed


def through_qc(clients, ids, order):
    path = f"/work-orders/{order['id']}"
    assigned = mutate(
        clients["production"],
        path + "/forward",
        order["version"],
        to="QC",
        recipient_id=ids["qc"],
    )
    queue = check(request_api(clients["qc"], "GET", "/qc/work-orders"), 200)
    assert order["id"] in {row["recordId"] for row in queue}
    check(request_api(clients["other_qc"], "GET", path), 404)
    mutate(clients["other_qc"], path + "/qc/return", assigned["version"], 404)
    mutate(
        clients["qc"],
        path + "/forward",
        assigned["version"],
        403,
        to="Accounts",
        recipient_id=ids["accountant"],
    )
    noted = mutate(
        clients["qc"],
        path + "/qc/issues",
        assigned["version"],
        type="issue",
        description="Fictional edge inspection",
    )
    returned = mutate(clients["qc"], path + "/qc/return", noted["version"])
    detail = check(request_api(clients["production"], "GET", path), 200)
    assert detail["ownerId"] == ids["production"] and detail["qcStatus"] == "Completed"
    assert any(row["description"] == "Fictional edge inspection" for row in detail["issues"])
    return returned


def race_close(clients, path, command):
    gate = Barrier(2)
    payloads = [command | {"request_id": str(uuid4())} for _ in clients]

    def send(client, payload):
        gate.wait(timeout=5)
        return request_api(client, "POST", path, json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [
            pool.submit(send, client, payload)
            for client, payload in zip(clients, payloads, strict=True)
        ]
        responses = [job.result(timeout=20) for job in jobs]
    codes = [response.status_code for response in responses]
    assert sorted(codes) == [200, 409]
    return payloads[codes.index(200)]


def closure_snapshot(engine, order):
    state = orders_snapshot(engine, order)
    with engine.connect() as conn:
        closed = conn.execute(
            text("SELECT * FROM cris_erp.work_order_closures WHERE order_id=:id"),
            {"id": order["id"]},
        ).all()
    return state, closed


def verify_closure(clients, engine, order, account_id, project, invoice, dc, checked_qc):
    path = f"/work-orders/{order['id']}"
    accountant_order = check(request_api(clients["accountant"], "GET", path), 200)
    assert accountant_order["stage"] == "CLOSED"
    assert accountant_order["closure"]["invoice"] == invoice
    assert accountant_order["closure"]["dc"] == dc
    assert accountant_order["closure"]["closedBy"] == account_id
    assert (accountant_order["po"], accountant_order["dc"]) == (project, INTAKE_DC)
    assert accountant_order["qcStatus"] == ("Completed" if checked_qc else None)
    production_order = check(request_api(clients["production"], "GET", path), 200)
    assert "closure" not in production_order
    assert invoice not in production_order["billing"].values() if invoice else True
    if checked_qc:
        assert "closure" not in check(request_api(clients["qc"], "GET", path), 200)
    state, closed = closure_snapshot(engine, order)
    assert len(closed) == 1 and str(closed[0].closed_by) == account_id
    row, assignments, transfers, audits, receipts = state[0][0]
    assert row[0].stage == "CLOSED" and all(x.ended_at is not None for x in assignments)
    assert len(transfers) == (10 if checked_qc else 8)
    assert len(assignments) == len(transfers) + 1
    assert len(receipts) == len(audits)
    assert [d["category"] for _, action, d in audits if action == "work_order.closed"] == [
        "INVOICE / DC"
    ]


def check_final_actions(clients, ids, apps, engines, order, project, invoice, dc, through_review):
    path = f"/work-orders/{order['id']}"
    accountant = clients["accountant"]
    mutate(
        clients["production"],
        path + "/forward",
        order["version"],
        422,
        to="Accounts",
        recipient_id=ids["inactive"],
    )
    forwarded = mutate(
        clients["production"],
        path + "/forward",
        order["version"],
        to="Accounts",
        recipient_id=ids["accountant"],
    )
    version = forwarded["version"]
    mutate(clients["md"], path + "/close", version, 403, invoice=invoice, dc=dc)
    mutate(accountant, path + "/close", version, 422)
    mutate(accountant, path + "/close", version - 1, 409, invoice=invoice, dc=dc)

    def fault(db):
        if any(
            isinstance(row, AuditEvent)
            and row.target_id == order["id"]
            and row.action == "work_order.closed"
            for row in db.new
        ):
            db.flush()
            db.execute(text("SELECT 1 / 0"))

    if through_review:
        baseline = closure_snapshot(engines[1], order)
        factory = apps[0].state.session_factory
        event.listen(factory, "before_commit", fault)
        try:
            mutate(accountant, path + "/close", version, 503, invoice=invoice, dc=dc)
        finally:
            event.remove(factory, "before_commit", fault)
        assert closure_snapshot(engines[1], order) == baseline
        winner = race_close(
            (accountant, clients["competitor"]),
            path + "/close",
            {"invoice": invoice, "dc": dc, "expected_version": version},
        )
        final = closure_snapshot(engines[1], order)
        check(request_api(accountant, "POST", path + "/close", json=winner), 200)
        check(
            request_api(accountant, "POST", path + "/close", json=winner | {"invoice": "changed"}),
            409,
        )
        assert closure_snapshot(engines[1], order) == final
    else:
        mutate(accountant, path + "/close", version, invoice=invoice, dc=dc)
    mutate(accountant, path + "/close", version + 1, 409, invoice=invoice, dc=dc)
    mutate(accountant, path + "/forward", version + 1, 409, recipient_id=ids["designer"])
    if through_review:
        mutate(clients["qc"], path + "/qc/return", version + 1, 409)
    verify_closure(
        clients, engines[1], order, ids["accountant"], project, invoice, dc, through_review
    )


def verify_restart(order_id, account, invoice, dc):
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
    order = check(request_api(client, "GET", "/work-orders/" + data["id"]), 200)
    assert order["stage"] == "CLOSED"
    assert (order["closure"]["invoice"], order["closure"]["dc"]) == (
        data["invoice"], data["dc"]
    )
"""
    env = dict(os.environ, PYTHONPATH=os.pathsep.join((".", "tests")), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-c", program],
        input=json.dumps({"id": order_id, "account": account, "invoice": invoice, "dc": dc}),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, "Fresh FastAPI process failed to read CLOSED order"


def test_committed_qc_and_final_closure(main_module, monkeypatch):
    if os.getenv("CRIS_CONCURRENCY_RUN_ID") != RUN_ID:
        pytest.fail("Exact closure rehearsal marker required")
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
        tables = HISTORY_TABLES + (
            "cris_erp.issues",
            "cris_erp.labour_entries",
            "cris_erp.fitter_allocations",
            "cris_erp.fitter_sessions",
            "cris_erp.work_order_closures",
        )
        baseline = existing_records(migrator, revision=CLOSURE_REVISION, tables=tables)
        stack.callback(ensure_preserved, migrator, baseline, revision=CLOSURE_REVISION)
        apps = [runtime_app(main_module.create_app) for _ in range(2)]
        engines = [app.state.session_factory.kw["bind"] for app in apps]
        for engine in engines:
            stack.callback(engine.dispose)
            verify_runtime(engine)
        with engines[0].connect() as first, engines[1].connect() as second:
            assert first.exec_driver_sql("SELECT pg_backend_pid()").scalar_one() != (
                second.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()
            )
        prefix = f"race-{RUN_ID}-closure-{uuid4().hex[:12]}"
        roles = dict(
            accountant="accountant",
            designer="designer",
            md="admin",
            production="production",
            buyer="procurement",
            team="fitter",
            qc="qc",
            other_qc="qc",
            inactive="accountant",
        )
        accounts, ids, clients = {}, {}, {}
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
        for role in ("designer", "team", "qc"):
            check(request_api(clients[role], "GET", "/audit-events"), 403)
        check(request_api(clients["md"], "GET", "/audit-events"), 200)
        clients["competitor"] = stack.enter_context(TestClient(apps[1], base_url=ORIGIN))
        sign_in(clients["competitor"], accounts["accountant"])
        for tag, invoice, dc, quality in (
            ("both", "INV-BOTH", "DC-BOTH", True),
            ("invoice", "INV-ONLY", "", False),
            ("dc", "", "DC-ONLY", False),
        ):
            project = f"{prefix}-{tag}"
            order = completed_fitter(clients, ids, migrator, monkeypatch, project)
            if quality:
                order = through_qc(clients, ids, order)
            check_final_actions(clients, ids, apps, engines, order, project, invoice, dc, quality)
            if quality:
                verify_restart(order["id"], accounts["accountant"], invoice, dc)
