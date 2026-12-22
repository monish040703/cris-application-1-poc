"""Code-level revised manufacturing tests. No live storage or PostgreSQL."""

import runpy
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_db
from app.workflow import procurement, service
from app.workflow.models import Assignment, DrawingRevision, MutationReceipt, Transfer, WorkOrder
from app.workflow.schemas import (
    DrawingSubmit,
    ManufacturingForward,
    ProcurementComplete,
    ReviewCommand,
)

NOW = datetime(2026, 11, 25, tzinfo=UTC)


@pytest.fixture
def flow(monkeypatch):
    ids = {
        role: uuid4() for role in ("designer", "admin", "production", "procurement", "accountant")
    }
    membership = {id: {role} for role, id in ids.items()}
    db = Mock()
    actor = SimpleNamespace(id=ids["admin"])
    identity = SimpleNamespace(user=actor, db=db, session=SimpleNamespace())
    order = WorkOrder(
        id=uuid4(),
        number="WO-TEST",
        workflow_version=2,
        stage="MD",
        owner_id=actor.id,
        created_at=NOW,
        version=2,
        billing_ready=False,
        invoice_completed=False,
    )
    revision = DrawingRevision(
        id=uuid4(),
        order_id=order.id,
        author_id=ids["designer"],
        number=1,
        submitted_at=NOW,
        reviewed_at=NOW,
        reviewed_by=ids["admin"],
        decision="Approved",
    )
    file = SimpleNamespace(id=uuid4(), order_id=order.id, size=1, sha256=b"x" * 32)
    assignment = Assignment(employee_id=actor.id, stage="MD", at=NOW)
    db.get.return_value = None
    db.scalar.return_value = SimpleNamespace(id=ids["production"])
    db.scalars.return_value = [file]
    for module in (service, procurement):
        monkeypatch.setattr(module, "role_keys", lambda _, id: membership.get(id, set()))
        monkeypatch.setattr(module, "utcnow", lambda: NOW)
    monkeypatch.setattr(
        service,
        "effective_permissions",
        lambda *_: {
            "work_orders.view",
            "drawings.approve",
            "drawings.upload",
            "workflow.forward",
        },
    )
    monkeypatch.setattr(service, "get_order", Mock(return_value=order))
    monkeypatch.setattr(procurement, "decision_history", lambda _, ids: dict.fromkeys(ids, {}))
    monkeypatch.setattr(procurement, "actor_assignment", lambda *_: assignment)
    monkeypatch.setattr(procurement, "latest_revision", Mock(return_value=revision))
    audit = Mock()
    monkeypatch.setattr(service, "record_event", audit)
    return SimpleNamespace(
        db=db,
        identity=identity,
        actor=actor,
        order=order,
        assignment=assignment,
        revision=revision,
        file=file,
        ids=ids,
        membership=membership,
        audit=audit,
    )


def assign(flow, role, stage):
    flow.actor.id = flow.ids[role]
    flow.order.owner_id, flow.order.stage = flow.actor.id, stage
    flow.assignment.employee_id, flow.assignment.stage = flow.actor.id, stage
    flow.assignment.ended_at = None


def forward(flow, stage, role):
    return ManufacturingForward(
        to=stage,
        recipient_id=flow.ids[role],
        note="Fictional handoff",
        expected_version=flow.order.version,
        request_id=uuid4(),
    )


@pytest.mark.parametrize("problem", ["missing", "pending", "held", "no_storage", "wrong_order"])
def test_production_requires_current_approved_verified_drawing(flow, monkeypatch, problem):
    if problem != "no_storage":
        monkeypatch.setattr(procurement, "storage_verified", lambda *_: True)
    if problem == "missing":
        procurement.latest_revision.return_value = None
    elif problem in {"pending", "held"}:
        flow.revision.decision = "On Hold" if problem == "held" else None
    elif problem == "wrong_order":
        flow.file.order_id = uuid4()
    with pytest.raises(HTTPException) as error:
        procurement.forward(flow.identity, flow.order.id, forward(flow, "Production", "production"))
    assert error.value.status_code == 409
    flow.db.add.assert_not_called()
    flow.db.commit.assert_not_called()


def test_designer_submits_md_holds_then_approves(flow, monkeypatch):
    assign(flow, "designer", "Designer")
    ids = flow.ids
    command = DrawingSubmit(
        file_ids=[flow.file.id], recipient_id=ids["admin"], expected_version=2, request_id=uuid4()
    )
    with pytest.raises(HTTPException) as error:
        procurement.submit_drawing(flow.identity, flow.order.id, command)
    assert error.value.status_code == 409
    flow.db.add.assert_not_called()
    monkeypatch.setattr(procurement, "storage_verified", lambda *_: True)
    flow.db.scalar.side_effect = [SimpleNamespace(id=ids["admin"]), 1]
    procurement.submit_drawing(flow.identity, flow.order.id, command)
    new = flow.db.add.call_args_list[0].args[0]
    assert new.number == 2 and new.submitted_at == NOW
    assert flow.order.stage == "MD" and flow.order.owner_id == ids["admin"]
    procurement.latest_revision.return_value = new
    assign(flow, "admin", "MD")
    review = ReviewCommand(
        type="review", revision_id=new.id, approve=False, request_id=uuid4(), expected_version=3
    )
    procurement.review_drawing(flow.identity, flow.order.id, review)
    assert new.decision == "On Hold"
    approve = review.model_copy(
        update={"approve": True, "expected_version": 4, "request_id": uuid4()}
    )
    procurement.review_drawing(flow.identity, flow.order.id, approve)
    assert new.decision == "Approved" and new.reviewed_by == ids["admin"]


def test_full_forward_return_and_audit(flow, monkeypatch):
    monkeypatch.setattr(procurement, "storage_verified", lambda *_: True)
    procurement.forward(flow.identity, flow.order.id, forward(flow, "Production", "production"))
    assert flow.order.production_owner_id == flow.ids["production"]
    assert flow.audit.call_args.kwargs["details"]["category"] == "PRODUCTION"
    assign(flow, "production", "Production")
    procurement.forward(flow.identity, flow.order.id, forward(flow, "Procurement", "procurement"))
    assert flow.order.owner_id == flow.ids["procurement"]
    assign(flow, "procurement", "Procurement")
    payload = ProcurementComplete(expected_version=4, request_id=uuid4())
    procurement.complete(flow.identity, flow.order.id, payload)
    assert flow.order.owner_id == flow.ids["production"]
    assert flow.order.procurement_completed_by == flow.ids["procurement"]
    assert flow.order.procurement_completed_at == NOW and flow.order.version == 5
    saved = [call.args[0] for call in flow.db.add.call_args_list[-3:]]
    assert isinstance(saved[0], Assignment) and saved[0].stage == "Production"
    assert isinstance(saved[1], Transfer) and saved[1].from_stage == "Procurement"
    assert isinstance(saved[2], MutationReceipt)
    assert flow.audit.call_args.kwargs["action"] == "work_order.procurement_completed"
    assert flow.audit.call_args.kwargs["details"]["category"] == "PROCUREMENT"
    assert flow.db.commit.call_count == 3
    service.get_order.assert_called_with(flow.identity, flow.order.id, lock=True)
    flow.db.get.return_value = SimpleNamespace(
        order_id=flow.order.id, fingerprint=service.fingerprint(payload)
    )
    assert procurement.complete(flow.identity, flow.order.id, payload) is flow.order
    assert flow.db.commit.call_count == 3
    flow.db.get.return_value = None
    with pytest.raises(HTTPException) as error:
        procurement.complete(
            flow.identity, flow.order.id, payload.model_copy(update={"request_id": uuid4()})
        )
    assert error.value.status_code == 409
    assert flow.db.commit.call_count == 3


@pytest.mark.parametrize(
    "problem",
    ["wrong_actor", "unassigned", "wrong_recipient", "inactive", "complete", "legacy", "closed"],
)
def test_production_forward_rejects_ineligible_requests(flow, problem):
    assign(flow, "production", "Production")
    flow.order.production_owner_id = flow.actor.id
    command = forward(flow, "Procurement", "procurement")
    if problem == "wrong_actor":
        flow.actor.id = flow.ids["procurement"]
    elif problem == "unassigned":
        flow.assignment.stage = "Accounts"
    elif problem == "wrong_recipient":
        flow.membership[flow.ids["procurement"]] = {"accountant"}
    elif problem == "inactive":
        flow.db.scalar.return_value = None
    elif problem == "complete":
        flow.order.procurement_completed_at = NOW
    elif problem == "legacy":
        flow.order.workflow_version = 1
    else:
        flow.order.invoice_completed = True
    with pytest.raises(HTTPException) as error:
        procurement.forward(flow.identity, flow.order.id, command)
    assert (
        error.value.status_code
        == {
            "wrong_actor": 403,
            "unassigned": 403,
            "wrong_recipient": 422,
            "inactive": 422,
            "complete": 409,
            "legacy": 409,
            "closed": 409,
        }[problem]
    )
    flow.db.add.assert_not_called()


def test_procurement_inbox_scopes_active_assignment(flow):
    assign(flow, "procurement", "Procurement")
    flow.db.scalars.return_value = [flow.order]
    assert procurement.inbox(flow.identity, "Procurement") == [flow.order]
    query = flow.db.scalars.call_args.args[0]
    compiled = query.compile(dialect=postgresql.dialect())
    assert "assignments.ended_at IS NULL" in str(compiled)
    assert flow.identity.user.id in compiled.params.values()
    flow.actor.id = flow.ids["accountant"]
    with pytest.raises(HTTPException) as error:
        procurement.inbox(flow.identity, "Procurement")
    assert error.value.status_code == 403


def test_procurement_return_rolls_back_session_when_commit_fails(flow):
    assign(flow, "procurement", "Procurement")
    flow.order.production_owner_id = flow.ids["production"]
    flow.db.commit.side_effect = SQLAlchemyError("fictional transaction failure")
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(session_factory=lambda: flow.db))
    )
    dependency = get_db(request)
    assert next(dependency) is flow.db
    with pytest.raises(SQLAlchemyError) as error:
        procurement.complete(
            flow.identity,
            flow.order.id,
            ProcurementComplete(expected_version=2, request_id=uuid4()),
        )
    with pytest.raises(SQLAlchemyError):
        dependency.throw(error.value)
    flow.db.rollback.assert_called_once()
    flow.db.close.assert_called_once()


def test_prepared_schema_matches_new_constraints():
    root = Path(__file__).parents[1]
    migration = runpy.run_path(str(root / "alembic/versions/0004_production_procurement.py"))
    ddl = "\n".join(migration["STATEMENTS"])
    assert migration["down_revision"] == "0003_revised_intake"
    assert "stage IN ('Accounts','Designer','MD','Production','Procurement')" in ddl
    assert "procurement_completed_at IS NULL OR stage = 'Production'" in ddl
    assert "DROP TABLE" not in ddl and "INSERT INTO cris_erp.work_orders" not in ddl


def test_individual_work_order_review_releases_only_two_of_eighty(flow, monkeypatch):
    from app.workflow.drawing_decisions import approved_file_ids
    from app.workflow.schemas import DrawingSubmit, ReviewDrawingFiles

    files = [
        SimpleNamespace(id=uuid4(), order_id=flow.order.id, size=4, sha256=b"a" * 32)
        for _ in range(80)
    ]
    assert (
        len(
            DrawingSubmit(
                expected_version=flow.order.version,
                request_id=uuid4(),
                recipient_id=uuid4(),
                file_ids=[row.id for row in files],
            ).file_ids
        )
        == 80
    )
    monkeypatch.setattr(procurement, "revision_files", lambda *_: files)
    checked = []
    monkeypatch.setattr(
        procurement, "storage_verified", lambda file, _: checked.append(file.id) or True
    )
    choices = [
        (files[0], "Approved"),
        (files[1], "Approved"),
        (files[2], "Rejected"),
        (files[3], "On Hold"),
    ]
    command = ReviewDrawingFiles(
        expected_version=flow.order.version,
        request_id=uuid4(),
        revision_id=flow.revision.id,
        decisions=[{"file_id": row.id, "decision": choice} for row, choice in choices],
    )
    procurement.review_files(flow.identity, flow.order.id, command)
    history = {row.file_id: [row] for row in flow.db.add_all.call_args.args[0]}
    selected = {files[0].id, files[1].id}
    assert (
        set(checked)
        == approved_file_ids(flow.revision, [row.id for row in files], history)
        == selected
    )
    monkeypatch.setattr(procurement, "decision_history", lambda *_: {flow.revision.id: history})
    checked.clear()
    procurement.verify_revision(flow.db, flow.revision, flow.order)
    assert set(checked) == selected
    monkeypatch.setattr(procurement, "storage_verified", lambda file, _: file.id != files[0].id)
    with pytest.raises(HTTPException, match="integrity"):
        procurement.verify_revision(flow.db, flow.revision, flow.order)
