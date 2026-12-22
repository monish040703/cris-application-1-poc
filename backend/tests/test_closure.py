"""Code checks for optional QC, closure contracts and transactional boundaries."""

import runpy
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_db
from app.workflow import closure, service
from app.workflow.models import Assignment, Issue, Transfer, WorkOrder, WorkOrderClosure
from app.workflow.schemas import CloseOrder, ManufacturingForward, QCIssue, QCReturn


@pytest.fixture
def flow(monkeypatch):
    ids = {name: uuid4() for name in ("production", "qc", "accounts", "order")}
    now = datetime(2026, 11, 25, tzinfo=UTC)
    order = WorkOrder(
        id=ids["order"],
        stage="Production",
        owner_id=ids["production"],
        production_owner_id=ids["production"],
        procurement_completed_at=now,
        workflow_version=2,
        version=7,
        po_number="original PO",
        dc_number="original DC",
        billing_ready=False,
        invoice_completed=False,
    )
    assignment = Assignment(employee_id=ids["production"], stage="Production", at=now)
    db = MagicMock()
    identity = SimpleNamespace(user=SimpleNamespace(id=ids["production"]), db=db)
    monkeypatch.setattr(closure, "assigned_order", MagicMock(return_value=(order, assignment)))
    monkeypatch.setattr(closure, "finish", MagicMock(return_value=order))
    monkeypatch.setattr(closure, "active_recipient", MagicMock())
    monkeypatch.setattr(closure, "utcnow", lambda: now)
    monkeypatch.setattr(closure, "require_code", MagicMock())
    monkeypatch.setattr(closure, "role_keys", lambda *args: {"accountant"})
    monkeypatch.setattr(closure, "actor_assignment", lambda *args: assignment)
    monkeypatch.setattr(service, "get_order", MagicMock(return_value=order))
    monkeypatch.setattr(service, "replay", MagicMock(return_value=None))
    db.get.return_value = SimpleNamespace(status="Completed")
    db.scalar.return_value = False
    return SimpleNamespace(
        order=order,
        assignment=assignment,
        db=db,
        identity=identity,
        ids=ids,
        now=now,
    )


def params(**fields):
    return dict(expected_version=7, request_id=uuid4(), **fields)


def change_actor(flow, stage, identity):
    flow.order.stage = flow.assignment.stage = stage
    value = flow.ids[identity]
    flow.order.owner_id = flow.assignment.employee_id = flow.identity.user.id = value


def test_qc_path_keeps_qc_findings_and_returns_to_original_production(flow):
    work, identity = flow.order, flow.identity
    closure.forward(
        identity, work.id, ManufacturingForward(**params(to="QC", recipient_id=flow.ids["qc"]))
    )
    assert work.stage == "QC" and work.owner_id == flow.ids["qc"] and not work.billing_ready
    assert flow.assignment.ended_at == flow.now
    change_actor(flow, "QC", "qc")
    closure.qc_issue(identity, work.id, QCIssue(**params(type="issue", description="  edge  ")))
    issue = flow.db.add.call_args.args[0]
    assert (
        isinstance(issue, Issue)
        and issue.description == "edge"
        and issue.actor_id == flow.ids["qc"]
    )
    assert closure.finish.call_args.args[-1] == {"category": "QC"}
    closure.qc_return(identity, work.id, QCReturn(**params()))
    assert work.stage == "Production" and work.owner_id == flow.ids["production"]
    assert isinstance(flow.db.add.call_args.args[0], Transfer)
    change_actor(flow, "Production", "production")
    closure.forward(
        identity,
        work.id,
        ManufacturingForward(**params(to="Accounts", recipient_id=flow.ids["accounts"])),
    )
    assert work.stage == "Accounts" and work.billing_ready


def test_production_can_skip_qc_after_fitter_completion(flow):
    closure.forward(
        flow.identity,
        flow.order.id,
        ManufacturingForward(**params(to="Accounts", recipient_id=flow.ids["accounts"])),
    )
    assert flow.order.stage == "Accounts" and flow.order.billing_ready


@pytest.mark.parametrize("problem", ["fitting", "wrong_controller", "inactive", "repeat_qc"])
def test_invalid_production_handoffs_fail_before_writing(flow, problem):
    target = "Accounts"
    expected = 409
    if problem == "fitting":
        flow.db.get.return_value.status = "Active"
    elif problem == "wrong_controller":
        flow.identity.user.id = uuid4()
        expected = 403
    elif problem == "inactive":
        closure.active_recipient.side_effect = HTTPException(422, "Inactive recipient")
        expected = 422
    else:
        target = "QC"
        flow.db.scalar.return_value = True
    employee = flow.ids["accounts" if target == "Accounts" else "qc"]
    with pytest.raises(HTTPException) as error:
        closure.forward(
            flow.identity,
            flow.order.id,
            ManufacturingForward(**params(to=target, recipient_id=employee)),
        )
    assert error.value.status_code == expected
    flow.db.add.assert_not_called()
    closure.finish.assert_not_called()


@pytest.mark.parametrize(("invoice", "dc"), [("INV-10", ""), ("", "DC-10"), ("INV-10", "DC-10")])
def test_closure_persists_final_identifiers_and_ends_assignment(flow, invoice, dc):
    change_actor(flow, "Accounts", "accounts")
    flow.order.billing_ready = True
    command = CloseOrder(**params(invoice=invoice, dc=dc))
    closure.close(flow.identity, flow.order.id, command)
    service.get_order.assert_called_once_with(flow.identity, flow.order.id, lock=True)
    row = flow.db.add.call_args.args[0]
    assert isinstance(row, WorkOrderClosure)
    assert (row.invoice_number, row.dc_number, row.closed_by, row.closed_at) == (
        invoice,
        dc,
        flow.ids["accounts"],
        flow.now,
    )
    assert (flow.order.po_number, flow.order.dc_number) == ("original PO", "original DC")
    assert (flow.order.stage, flow.assignment.ended_at) == ("CLOSED", flow.now)
    assert closure.finish.call_args.args[-1] == {"category": "INVOICE / DC", "stage": "CLOSED"}
    with pytest.raises(HTTPException, match="read-only"):
        closure.close(flow.identity, flow.order.id, CloseOrder(**params(invoice=invoice, dc=dc)))
    service.replay.return_value = flow.order.id
    closure.close(flow.identity, flow.order.id, command)
    assert flow.db.add.call_count == 1 and closure.finish.call_count == 1


def test_invalid_closure_contracts():
    with pytest.raises(ValidationError, match="final Invoice Number"):
        CloseOrder(**params(invoice="  ", dc=""))
    with pytest.raises(ValidationError, match="DC Date"):
        CloseOrder(**params(invoice="INV", dc_date="2026-11-25"))


def test_admin_cannot_close_and_accountant_must_own_assignment(flow, monkeypatch):
    change_actor(flow, "Accounts", "accounts")
    flow.order.billing_ready = True
    command = CloseOrder(**params(dc="DC"))
    monkeypatch.setattr(closure, "role_keys", lambda *args: {"admin"})
    with pytest.raises(HTTPException, match="assigned Accountant"):
        closure.close(flow.identity, flow.order.id, command)
    monkeypatch.setattr(closure, "role_keys", lambda *args: {"accountant"})
    flow.identity.user.id = uuid4()
    with pytest.raises(HTTPException, match="not assigned"):
        closure.close(flow.identity, flow.order.id, command)
    flow.db.add.assert_not_called()


def test_stale_close_rejects_without_writes(flow):
    change_actor(flow, "Accounts", "accounts")
    flow.order.billing_ready = True
    flow.order.version += 1
    with pytest.raises(HTTPException, match="changed"):
        closure.close(flow.identity, flow.order.id, CloseOrder(**params(invoice="INV")))
    flow.db.add.assert_not_called()


def test_close_leaves_rollback_to_request_session_on_transaction_error(flow):
    change_actor(flow, "Accounts", "accounts")
    flow.order.billing_ready = True
    closure.finish.side_effect = SQLAlchemyError("forced transaction error")
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(session_factory=lambda: flow.db))
    )
    dependency = get_db(request)
    assert next(dependency) is flow.db
    with pytest.raises(SQLAlchemyError):
        try:
            closure.close(flow.identity, flow.order.id, CloseOrder(**params(invoice="INV")))
        except SQLAlchemyError as error:
            dependency.throw(error)
    flow.db.rollback.assert_called_once()
    flow.db.close.assert_called_once()


def test_qc_queue_is_current_assignment_scoped(flow, monkeypatch):
    monkeypatch.setattr(closure, "role_keys", lambda *args: {"qc"})
    monkeypatch.setattr(closure, "visible_query", lambda _: service.select(WorkOrder))
    closure.qc_orders(flow.identity)
    sql = str(flow.db.scalars.call_args.args[0].compile(dialect=postgresql.dialect()))
    assert "work_orders.owner_id =" in sql and "assignments.ended_at IS NULL" in sql
    monkeypatch.setattr(closure, "role_keys", lambda *args: {"fitter"})
    with pytest.raises(HTTPException, match="Department access denied"):
        closure.qc_orders(flow.identity)


def test_prepared_closure_revision_matches_models():
    root = Path(__file__).parents[1]
    migration = runpy.run_path(str(root / "alembic/versions/0006_qc_closure.py"))
    ddl = " ".join(" ".join(migration["STATEMENTS"]).split())
    ddl = ddl.replace("'QC', 'Production'", "'QC','Production'")
    assert migration["down_revision"] == "0005_fitter_tracking"
    for constraint in WorkOrder.__table__.constraints:
        if constraint.name in {
            "ck_work_orders_stage",
            "ck_work_orders_workflow_version_stage",
            "ck_work_orders_procurement_state",
        }:
            assert str(constraint.sqltext) in ddl
    for constraint in WorkOrderClosure.__table__.constraints:
        assert constraint.name in ddl
    assert "DROP TABLE" not in ddl


def test_final_identifiers_are_available_only_in_billing_view(flow):
    from app.workflow.serializers import order_views

    flow.order.stage = "CLOSED"
    flow.order.quantity = 1
    private = WorkOrderClosure(
        order_id=flow.order.id,
        invoice_number="INV-FINAL",
        dc_number="DC-FINAL",
        closed_by=flow.ids["accounts"],
        closed_at=flow.now,
    )

    def rows(query):
        return [private] if query.column_descriptions[0]["entity"] is WorkOrderClosure else []

    flow.db.scalars.side_effect = rows
    public = order_views(flow.db, [flow.order], billing=False)[0]
    assert "closure" not in public and "DC-FINAL" not in str(public)
    final = order_views(flow.db, [flow.order], billing=True)[0]
    assert final["closure"]["dc"] == "DC-FINAL" and final["dc"] == "original DC"


def test_qc_cannot_use_production_forward(flow, monkeypatch):
    from app.workflow import procurement

    monkeypatch.setattr(closure, "assigned_order", procurement.assigned_order)
    monkeypatch.setattr(procurement, "require_code", MagicMock())
    monkeypatch.setattr(procurement, "role_keys", lambda *args: {"qc"})
    with pytest.raises(HTTPException) as error:
        closure.forward(
            flow.identity,
            flow.order.id,
            ManufacturingForward(**params(to="Accounts", recipient_id=flow.ids["accounts"])),
        )
    assert error.value.status_code == 403
    flow.db.add.assert_not_called()
