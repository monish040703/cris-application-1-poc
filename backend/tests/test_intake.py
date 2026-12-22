"""Revised intake contracts with no database connections."""

import runpy
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.dependencies import require_ready
from app.config import Settings
from app.workflow import actions, routes, service
from app.workflow.models import Assignment, MutationReceipt, Transfer, WorkOrder
from app.workflow.schemas import CreateOrder, EditOrder, IntakeForward, TransferCommand

FIELDS = dict(
    project="Fictional bracket",
    projectType="Laser Cutting",
    po="",
    dc="DC-TEST",
    quantity="2.5",
    unit="pieces",
    start="2026-11-25",
    due="2026-11-26",
    priority="Urgent",
)


@pytest.fixture(autouse=True)
def no_connections(monkeypatch):
    monkeypatch.setattr("psycopg.connect", Mock(side_effect=AssertionError("No database access")))


@pytest.fixture
def intake(monkeypatch):
    db = Mock()
    user = SimpleNamespace(id=uuid4())
    identity = SimpleNamespace(db=db, user=user, session=SimpleNamespace())
    now = datetime(2026, 11, 25, tzinfo=UTC)
    order = WorkOrder(
        id=uuid4(),
        number="WO-1100",
        workflow_version=2,
        stage="Accounts",
        version=5,
        owner_id=user.id,
        created_by=user.id,
        created_at=now,
        billing_ready=False,
        invoice_completed=False,
    )
    current = Assignment(employee_id=user.id, order_id=order.id, stage="Accounts", at=now)
    command = IntakeForward(
        recipient_id=uuid4(), note="  Delivery note  ", expected_version=5, request_id=uuid4()
    )
    roles = {user.id: {"accountant"}, command.recipient_id: {"designer"}}
    for module in (service, actions):
        monkeypatch.setattr(module, "role_keys", lambda db, uid: roles.get(uid, set()))
    monkeypatch.setattr(
        service,
        "effective_permissions",
        lambda *_: {
            "workflow.forward",
            "work_orders.view",
            "work_orders.create",
            "work_orders.edit",
        },
    )
    monkeypatch.setattr(service, "get_order", Mock(return_value=order))
    monkeypatch.setattr(actions, "actor_assignment", lambda *_: current)
    monkeypatch.setattr(service, "actor_assignment", lambda *_: current)
    monkeypatch.setattr(actions, "utcnow", lambda: now)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    audit = Mock()
    monkeypatch.setattr(service, "record_event", audit)
    db.get.return_value = None
    db.scalar.return_value = SimpleNamespace(id=command.recipient_id)
    return SimpleNamespace(
        identity=identity,
        db=db,
        order=order,
        current=current,
        command=command,
        roles=roles,
        audit=audit,
        now=now,
    )


def test_forward_commits_assignment_transfer_receipt_and_audit_together(intake):
    item = intake
    actions.forward_intake(item.identity, item.order.id, item.command)
    assignment, transfer, receipt = [call.args[0] for call in item.db.add.call_args_list]
    assert isinstance(assignment, Assignment) and assignment.stage == "Designer"
    assert assignment.employee_id == item.command.recipient_id
    assert item.order.stage == "Designer" and item.order.owner_id == assignment.employee_id
    assert item.order.version == 6 and item.current.ended_at == item.now
    assert isinstance(transfer, Transfer) and transfer.remarks == "Delivery note"
    assert transfer.actor_id == transfer.from_employee_id == item.identity.user.id
    assert transfer.recipient_id == assignment.employee_id and transfer.at == item.now
    assert isinstance(receipt, MutationReceipt) and receipt.request_id == item.command.request_id
    assert item.audit.call_args.kwargs["action"] == "work_order.forward"
    assert item.audit.call_args.kwargs["details"]["recipient_id"] == str(assignment.employee_id)
    item.db.commit.assert_called_once()


@pytest.mark.parametrize(
    "case,code",
    [
        ("unassigned", 403),
        ("not_accountant", 403),
        ("stale", 409),
        ("historical", 409),
        ("already_forwarded", 409),
        ("wrong_role", 422),
        ("inactive", 422),
        ("self", 422),
    ],
)
def test_forward_rejections_do_not_write(intake, case, code):
    item = intake
    if case == "unassigned":
        item.order.owner_id = uuid4()
    elif case == "not_accountant":
        item.roles[item.identity.user.id] = {"admin"}
    elif case == "stale":
        item.order.version += 1
    elif case == "historical":
        item.order.workflow_version = 1
    elif case == "already_forwarded":
        item.order.stage = "Designer"
    elif case == "wrong_role":
        item.roles[item.command.recipient_id] = {"procurement"}
    elif case == "inactive":
        item.db.scalar.return_value = None
    elif case == "self":
        item.command.recipient_id = item.identity.user.id
    with pytest.raises(HTTPException) as exc:
        actions.forward_intake(item.identity, item.order.id, item.command)
    assert exc.value.status_code == code
    item.db.add.assert_not_called()
    item.db.commit.assert_not_called()
    item.audit.assert_not_called()


def test_forward_retry_replays_after_lock_without_recording_twice(intake):
    item = intake
    item.order.stage = "Designer"
    item.order.version = 6
    item.db.get.return_value = SimpleNamespace(
        fingerprint=service.fingerprint(item.command),
        order_id=item.order.id,
    )
    assert actions.forward_intake(item.identity, item.order.id, item.command) is item.order
    item.db.add.assert_not_called()
    item.db.commit.assert_not_called()
    changed = item.command.model_copy(update={"note": "Changed input"})
    with pytest.raises(HTTPException) as exc:
        actions.forward_intake(item.identity, item.order.id, changed)
    assert exc.value.status_code == 409


def test_create_skips_occupied_automatic_number_and_starts_in_revised_intake(intake):
    counter = SimpleNamespace(next_number=1100)
    intake.db.scalar.side_effect = [counter, uuid4(), None]
    order = service.create_order(intake.identity, CreateOrder(**FIELDS, request_id=uuid4()))
    assert (order.number, order.stage, order.workflow_version) == ("WO-1101", "Accounts", 2)
    assert order.owner_id == order.created_by == intake.identity.user.id
    assert (order.po_number, order.dc_number) == ("", "DC-TEST")
    assert order.project_type == "Laser Cutting" and not order.invoice_completed
    intake.db.commit.assert_called_once()


def test_edit_preserves_number_and_requires_current_owner(intake):
    payload = EditOrder(**FIELDS, expected_version=5, request_id=uuid4())
    intake.order.owner_id = uuid4()
    with pytest.raises(HTTPException) as exc:
        service.edit_order(intake.identity, intake.order.id, payload)
    assert exc.value.status_code == 403
    intake.order.owner_id = intake.identity.user.id
    order = service.edit_order(intake.identity, intake.order.id, payload)
    assert order.number == "WO-1100" and order.project == FIELDS["project"]


def test_endpoint_command_only_accepts_designer_and_no_actor():
    base = dict(recipient_id=uuid4(), expected_version=1, request_id=uuid4())
    assert IntakeForward(**base).to == "Designer"
    for extra in ({"to": "Supervisor"}, {"to": "MD"}, {"actor_id": uuid4()}, {"type": "reforward"}):
        with pytest.raises(ValidationError):
            IntakeForward(**base, **extra)


def test_obsolete_action_adapter_cannot_reach_legacy_mutations(intake):
    legacy = TransferCommand(**intake.command.model_dump())
    legacy.to = "Supervisor"
    with pytest.raises(HTTPException) as exc:
        routes.action(intake.order.id, legacy, intake.identity)
    assert exc.value.status_code == 409
    intake.db.add.assert_not_called()


def test_forward_endpoint_rejects_anonymous(application):
    application.state.settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test@127.0.0.1:1/test",
        public_app_origin="https://testserver",
        auth_throttle_hmac_key="isolated-fake-key-" * 3,
    )
    path = f"/api/v1/work-orders/{uuid4()}/forward"
    command = IntakeForward(recipient_id=uuid4(), expected_version=1, request_id=uuid4())
    with TestClient(application, base_url="https://testserver") as client:
        assert (
            path.replace(path.split("/")[-2], "{order_id}")
            in client.get("/openapi.json").json()["paths"]
        )
        assert client.post(path, json=command.model_dump(mode="json")).status_code == 401


def test_http_intake_and_retired_actions(application, intake, monkeypatch):
    application.dependency_overrides[require_ready] = lambda: intake.identity
    monkeypatch.setattr(
        "app.rbac.dependencies.effective_permissions",
        lambda *_: {"workflow.forward", "drawings.upload", "drawings.view"},
    )
    path = f"/api/v1/work-orders/{intake.order.id}"
    body = intake.command.model_dump(mode="json")
    with TestClient(application, base_url="https://testserver") as client:
        assert client.post(path + "/actions", json={**body, "to": "Supervisor"}).status_code == 409
        assert client.post(path + "/files?filename=drawing.step").status_code == 409
        assert client.get(path + f"/files/{uuid4()}").status_code == 409
        intake.db.scalar.assert_not_called()
        intake.db.add.assert_not_called()
        response = client.post(path + "/forward", json=body)
        assert response.status_code == 200
        assert response.json() == {"id": str(intake.order.id), "number": "WO-1100", "version": 6}
        intake.db.commit.assert_called_once()


def test_additive_migration_matches_work_order_constraints():
    path = Path(__file__).parents[1] / "alembic/versions/0003_revised_intake.py"
    migration = runpy.run_path(str(path))
    sql = "\n".join(migration["STATEMENTS"])
    assert migration["down_revision"] == "0002_workflow"
    assert "ADD COLUMN workflow_version INTEGER DEFAULT 1 NOT NULL" in sql
    assert "DROP " not in sql and "UPDATE " not in sql
    assert "workflow_version = 2 AND stage IN ('Accounts', 'Designer')" in sql
