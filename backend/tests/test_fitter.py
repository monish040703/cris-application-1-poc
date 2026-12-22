"""Code-only checks for Fitter work, using server time under test control."""

import runpy
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex

from app.workflow import fitter
from app.workflow.models import FitterAllocation, FitterSession, LabourEntry, WorkOrder
from app.workflow.schemas import FitterAllocate, FitterHoldDecision, FitterTimer, HoursCommand


@pytest.fixture
def flow(monkeypatch):
    actor, production, order_id = uuid4(), uuid4(), uuid4()
    db = MagicMock()
    now = datetime(2026, 11, 25, tzinfo=UTC)
    order = WorkOrder(
        id=order_id,
        stage="Fitter",
        owner_id=actor,
        production_owner_id=production,
        procurement_completed_at=now,
        version=3,
    )
    allocation = FitterAllocation(order_id=order_id, fitter_id=actor, status="Active", helpers=2)
    session = FitterSession(order_id=order_id, fitter_id=actor, started_at=now)
    identity = SimpleNamespace(user=SimpleNamespace(id=actor), db=db)
    monkeypatch.setattr(
        fitter,
        "assigned_order",
        MagicMock(return_value=(order, SimpleNamespace(at=now, employee_id=actor, ended_at=None))),
    )
    monkeypatch.setattr(fitter, "finish", MagicMock(return_value=order))
    monkeypatch.setattr(fitter, "require_code", MagicMock())
    monkeypatch.setattr(fitter, "active_recipient", MagicMock())
    monkeypatch.setattr(fitter, "utcnow", lambda: now + timedelta(minutes=20))
    db.get.return_value = allocation
    db.scalar.return_value = session
    return SimpleNamespace(
        identity=identity,
        db=db,
        order=order,
        allocation=allocation,
        session=session,
        now=now,
    )


def command(kind):
    return FitterTimer(type=kind, expected_version=3, request_id=uuid4())


def test_allocation_records_helpers_without_opening_session(flow):
    flow.order.owner_id = flow.order.production_owner_id
    flow.identity.user.id = flow.order.owner_id
    flow.order.stage = "Production"
    flow.db.get.return_value = None
    payload = FitterAllocate(
        recipient_id=flow.allocation.fitter_id, helpers=2, expected_version=3, request_id=uuid4()
    )
    fitter.allocate(flow.identity, flow.order.id, payload)
    records = [call.args[0] for call in flow.db.add.call_args_list]
    saved = next(row for row in records if isinstance(row, FitterAllocation))
    assert saved.status == "Not Started" and saved.helpers == 2
    assert saved.allocated_by == flow.order.production_owner_id
    assert not any(isinstance(row, FitterSession) for row in records)
    assert flow.order.stage == "Fitter" and flow.order.owner_id == payload.recipient_id
    fitter.active_recipient.assert_called_once_with(
        flow.db, payload.recipient_id, "Fitter", lock=True
    )


@pytest.mark.parametrize("helpers", [-1, 0.5, True, 2147483648])
def test_invalid_helper_counts(helpers):
    with pytest.raises(ValidationError):
        FitterAllocate(
            recipient_id=uuid4(), helpers=helpers, expected_version=3, request_id=uuid4()
        )


def test_switch_and_resume_accumulates_independent_times(flow, monkeypatch):
    first = flow.order
    second = WorkOrder(id=uuid4(), stage="Fitter", owner_id=first.owner_id, version=1)
    next_allocation = FitterAllocation(
        order_id=second.id,
        fitter_id=first.owner_id,
        status="Not Started",
        helpers=0,
    )
    flow.db.get.side_effect = lambda model, key, **kwargs: {
        (WorkOrder, first.id): first,
        (WorkOrder, second.id): second,
        (FitterAllocation, first.id): flow.allocation,
        (FitterAllocation, second.id): next_allocation,
    }[(model, key)]
    fitter.assigned_order.return_value = (second, object())
    fitter.timer(flow.identity, second.id, command("start"))
    flow.db.execute.assert_called_once()
    assert "pg_advisory_xact_lock" in str(flow.db.execute.call_args.args[0])
    assert flow.session.ended_at == flow.now + timedelta(minutes=20)
    assert flow.allocation.status == "Paused — Work Switched" and first.version == 4
    flow.db.flush.assert_called_once()
    running = flow.db.add.call_args.args[0]
    assert running.order_id == second.id and next_allocation.status == "Active"
    flow.db.scalar.return_value = running
    fitter.assigned_order.return_value = (first, object())
    later = flow.now + timedelta(minutes=35)
    monkeypatch.setattr(fitter, "utcnow", lambda: later)
    fitter.timer(flow.identity, first.id, command("resume"))
    resumed = flow.db.add.call_args.args[0]
    assert resumed.order_id == first.id and running.ended_at == later
    assert next_allocation.status == "Paused — Work Switched"
    assert fitter.elapsed([flow.session, resumed], later) == 1200
    assert fitter.elapsed([running], later) == 900
    assert fitter.elapsed([flow.session, resumed], later + timedelta(minutes=1)) == 1260


@pytest.mark.parametrize(
    ("approve", "outcome"), [(True, "On Hold — Approved"), (False, "Hold Rejected")]
)
def test_hold_pauses_until_explicit_resume(flow, monkeypatch, approve, outcome):
    fitter.timer(flow.identity, flow.order.id, command("request_hold"))
    assert flow.allocation.status == "Hold Approval Pending"
    assert flow.allocation.hold_requested_at == flow.session.ended_at
    with pytest.raises(HTTPException, match="available Start or Resume"):
        fitter.timer(flow.identity, flow.order.id, command("resume"))
    decision = FitterHoldDecision(approve=approve, expected_version=3, request_id=uuid4())
    monkeypatch.setattr(fitter, "locked_mutation", lambda *args: (flow.order, False))
    monkeypatch.setattr(fitter, "role_keys", lambda *args: {"production"})
    with pytest.raises(HTTPException, match="original Production"):
        fitter.decide_hold(flow.identity, flow.order.id, decision)
    flow.identity.user.id = flow.order.production_owner_id
    fitter.decide_hold(flow.identity, flow.order.id, decision)
    assert flow.allocation.status == outcome and flow.allocation.hold_decided_at
    assert flow.session.ended_at is not None
    with pytest.raises(HTTPException, match="Start or resume"):
        fitter.timer(flow.identity, flow.order.id, command("complete"))


def test_completion_stops_and_returns_original_production(flow):
    fitter.timer(flow.identity, flow.order.id, command("complete"))
    assert flow.allocation.status == "Completed"
    assert flow.allocation.completed_at == flow.session.ended_at
    assert (
        flow.order.owner_id == flow.order.production_owner_id and flow.order.stage == "Production"
    )
    fitter.active_recipient.assert_called_once_with(
        flow.db,
        flow.order.production_owner_id,
        "Production",
        lock=True,
    )


def test_replay_does_not_create_timer_session(flow):
    fitter.assigned_order.return_value = (flow.order, None)
    fitter.timer(flow.identity, flow.order.id, command("start"))
    flow.db.add.assert_not_called()
    fitter.finish.assert_not_called()


def test_labour_records_separately_from_timer(flow):
    flow.db.scalar.return_value = None
    payload = HoursCommand(
        type="hours",
        person=" Fictional Helper ",
        date=date(2026, 11, 25),
        hours="2.5",
        expected_version=3,
        request_id=uuid4(),
    )
    fitter.labour(flow.identity, flow.order.id, payload)
    entry = flow.db.add.call_args.args[0]
    assert isinstance(entry, LabourEntry) and entry.normalized_person == "fictional helper"
    assert entry.actor_id == flow.identity.user.id and flow.session.ended_at is None


def test_prepared_fitter_schema_enforces_session_integrity():
    root = Path(__file__).parents[1]
    migration = runpy.run_path(str(root / "alembic/versions/0005_fitter_tracking.py"))
    assert migration["down_revision"] == "0004_production_procurement"
    ddl = " ".join(" ".join(migration["STATEMENTS"]).split())
    ddl = ddl.replace("'QC', 'Production'", "'QC','Production'")
    assert "stage <> 'Fitter' OR procurement_completed_at IS NOT NULL" in ddl
    assert "stage NOT IN ('Production','Procurement','Fitter')" in ddl
    index = next(i for i in FitterSession.__table__.indexes if i.unique)
    compiled = str(CreateIndex(index).compile(dialect=postgresql.dialect()))
    assert compiled in ddl
    assert "FOREIGN KEY (order_id, fitter_id)" in ddl
    assert "DROP TABLE" not in ddl


def test_fitter_inbox_query_requires_current_assignment(flow, monkeypatch):
    monkeypatch.setattr(fitter, "role_keys", lambda *args: {"fitter"})
    fitter.read_orders(flow.identity, "fitter")
    query = flow.db.execute.call_args.args[0]
    sql = str(query.compile(dialect=postgresql.dialect()))
    assert "fitter_allocations.fitter_id" in sql and "work_orders.owner_id =" in sql
    assert "assignments.employee_id =" in sql and "assignments.ended_at IS NULL" in sql
    with pytest.raises(HTTPException, match="Department access denied"):
        fitter.read_orders(flow.identity, "production")


def test_fitter_endpoints_require_employee_session(client, monkeypatch):
    settings = client.app.state.settings
    monkeypatch.setattr(settings, "public_app_origin", "https://example.test")
    monkeypatch.setattr(settings, "auth_throttle_hmac_key", "test-only-configuration")
    order_id = uuid4()
    payload = {"request_id": str(uuid4()), "expected_version": 1}
    for path in ("/fitter/work-orders", "/production/fitter-work-orders"):
        assert client.get("/api/v1" + path).status_code == 401
    commands = {
        "allocate": {"recipient_id": str(uuid4()), "helpers": 0},
        "timer": {"type": "start"},
        "hold": {"approve": True},
        "labour": {"type": "hours", "person": "Helper", "date": "2026-11-25", "hours": 1},
    }
    for action, fields in commands.items():
        response = client.post(
            f"/api/v1/work-orders/{order_id}/fitter/{action}", json=payload | fields
        )
        assert response.status_code == 401
