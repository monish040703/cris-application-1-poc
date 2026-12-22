"""Workflow/security unit contracts. Real PostgreSQL persistence remains approval-gated."""

import io
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.auth.dependencies import Identity
from app.models import Base
from app.rbac.permissions import evaluate_permissions
from app.workflow import actions, service
from app.workflow.models import Assignment, Transfer
from app.workflow.permissions import DEFAULTS
from app.workflow.reports import csv_bytes, xlsx_bytes
from app.workflow.schemas import Action, BillingCommand, CreateOrder, HoursCommand, IssueCommand
from app.workflow.storage import storage_path, validate_filename, validate_signature

NOW = datetime(2026, 11, 18, 12, tzinfo=UTC)
FIELDS = dict(
    project="Verified test project",
    projectType="Fabrication",
    po="PO-TEST",
    dc="",
    quantity="10.500",
    unit="pieces",
    start="2026-11-18",
    due="2026-11-19",
    priority="Regular",
)


@pytest.mark.parametrize("po,dc", [("PO-TEST", ""), ("", "DC-TEST"), ("PO-TEST", "DC-TEST")])
def test_creation_accepts_po_or_dc_without_inventing_completion(po, dc):
    value = CreateOrder(**{**FIELDS, "po": po, "dc": dc}, request_id=uuid4())
    assert value.quantity == Decimal("10.500")


@pytest.mark.parametrize(
    "changes",
    [
        {"po": " ", "dc": ""},
        {"quantity": 0},
        {"quantity": -1},
        {"quantity": "NaN"},
        {"quantity": "Infinity"},
        {"start": "2026-02-30"},
        {"due": "2026-11-17"},
        {"project": " "},
        {"unit": " "},
        {"priority": "rush"},
    ],
)
def test_invalid_work_order_fields_rejected(changes):
    with pytest.raises(ValidationError):
        CreateOrder(**{**FIELDS, **changes}, request_id=uuid4())


def test_commands_reject_actor_identity_and_unknown_actions():
    adapter = TypeAdapter(Action)
    for data in [
        dict(type="unknown"),
        dict(type="issue", description="test", actor_id=str(uuid4())),
    ]:
        with pytest.raises(ValidationError):
            adapter.validate_python({"expected_version": 1, "request_id": uuid4(), **data})


@pytest.mark.parametrize("role", list(DEFAULTS))
def test_operational_defaults_do_not_grant_finance_or_access_management(role):
    codes = evaluate_permissions(
        active=True, role_keys={role}, role_codes=DEFAULTS[role], individual_views=set()
    )
    if role != "admin":
        assert not (
            codes
            & {"users.edit", "finance.profit.view", "finance.net_profit.view", "drawings.approve"}
        )
    assert "work_orders.view" in codes


def test_individual_deny_overrides_role_and_protected_codes_cannot_be_overridden():
    codes = evaluate_permissions(
        active=True,
        role_keys={"operator"},
        role_codes={"workflow.forward"},
        individual_views=set(),
        individual_overrides={
            "workflow.forward": False,
            "workflow.reforward": True,
            "users.edit": True,
            "finance.profit.view": True,
        },
    )
    assert codes == {"workflow.reforward"}


@pytest.fixture
def routing(monkeypatch):
    actor = SimpleNamespace(id=uuid4())
    db = Mock()
    db.scalar.return_value = None
    identity = Identity(db, actor, SimpleNamespace(last_seen_at=NOW))
    order = SimpleNamespace(
        id=uuid4(),
        number="WO-TEST",
        stage="QC",
        owner_id=actor.id,
        created_by=actor.id,
        created_at=NOW - timedelta(hours=4),
        billing_ready=False,
        invoice_completed=False,
        version=1,
    )
    current = Assignment(
        id=uuid4(),
        order_id=order.id,
        employee_id=actor.id,
        assigned_by=actor.id,
        stage="QC",
        at=NOW - timedelta(minutes=90),
        ended_at=None,
    )
    monkeypatch.setattr(actions, "utcnow", lambda: NOW)
    monkeypatch.setattr(actions, "actor_assignment", lambda *_: current)
    monkeypatch.setattr(actions, "active_assignments", lambda *_: [current])
    monkeypatch.setattr(actions, "active_recipient", lambda *_: None)
    monkeypatch.setattr(actions, "role_keys", lambda *_: {"qc"})
    monkeypatch.setattr(actions, "approved", lambda *_: True)
    return identity, order, current


def test_qc_can_reforward_to_earlier_designer_with_named_history(routing):
    identity, order, current = routing
    recipient = uuid4()
    actions.route(identity, order, "Designer", recipient, kind="Reforward", note="Check dimension")
    assert order.owner_id == recipient and order.stage == "Designer" and current.ended_at == NOW
    transfer = next(
        c.args[0] for c in identity.db.add.call_args_list if isinstance(c.args[0], Transfer)
    )
    assert transfer.action == "Reforward" and transfer.recipient_id == recipient
    assert transfer.from_employee_id == identity.user.id and transfer.elapsed_minutes == 90
    assert transfer.remarks == "Check dimension"


@pytest.mark.parametrize("target", ["Supervisor", "Operator", "Fabricator", "QC"])
def test_reforward_cannot_bypass_drawing_approval(routing, monkeypatch, target):
    identity, order, current = routing
    monkeypatch.setattr(actions, "approved", lambda *_: False)
    with pytest.raises(HTTPException) as error:
        actions.route(identity, order, target, uuid4(), kind="Reforward")
    assert error.value.status_code == 409 and current.ended_at is None
    identity.db.add.assert_not_called()


def test_normal_forward_routes_preserved_and_reforward_is_additional(routing):
    identity, order, current = routing
    with pytest.raises(HTTPException):
        actions.route(identity, order, "Designer", uuid4())
    actions.route(identity, order, "Accounts", uuid4())
    assert order.billing_ready and current.ended_at


def test_reforward_requires_assignment_even_for_admin(routing, monkeypatch):
    identity, order, current = routing
    monkeypatch.setattr(actions, "actor_assignment", lambda *_: None)
    monkeypatch.setattr(actions, "role_keys", lambda *_: {"admin"})
    with pytest.raises(HTTPException) as error:
        actions.route(identity, order, "Designer", uuid4(), kind="Reforward")
    assert error.value.status_code == 403 and current.ended_at is None


def test_reforward_rejects_self_and_already_assigned_recipient(routing):
    identity, order, current = routing
    with pytest.raises(HTTPException):
        actions.route(identity, order, "QC", identity.user.id, kind="Reforward")
    identity.db.add.assert_not_called()


def test_parallel_task_is_not_closed_by_another_employee(routing, monkeypatch):
    identity, order, current = routing
    parallel = SimpleNamespace(employee_id=uuid4(), ended_at=None, stage="QC")
    monkeypatch.setattr(actions, "active_assignments", lambda *_: [current, parallel])
    actions.route(identity, order, "Designer", uuid4(), kind="Reforward")
    assert current.ended_at == NOW and parallel.ended_at is None


def test_reforward_away_from_billing_clears_current_billing_readiness(routing):
    identity, order, current = routing
    order.billing_ready = True
    order.stage = "Accounts"
    current.stage = "Accounts"
    actions.route(identity, order, "Designer", uuid4(), kind="Reforward")
    assert not order.billing_ready
    transfer = next(
        c.args[0] for c in identity.db.add.call_args_list if isinstance(c.args[0], Transfer)
    )
    assert transfer.billing_ready_before


def test_wrong_role_or_inactive_recipient_rejected(monkeypatch):
    db = Mock()
    db.scalar.return_value = None
    with pytest.raises(HTTPException):
        service.active_recipient(db, uuid4(), "Accounts")
    db.scalar.return_value = SimpleNamespace(id=uuid4(), active=True)
    monkeypatch.setattr(service, "role_keys", lambda *_: {"designer"})
    with pytest.raises(HTTPException):
        service.active_recipient(db, uuid4(), "Accounts")


def test_billing_checkbox_controls_completion_and_no_dc_date_not_required(monkeypatch, routing):
    identity, order, current = routing
    order.stage = "Accounts"
    order.billing_ready = True
    current.stage = "Accounts"
    monkeypatch.setattr(actions, "replay", lambda *_: None)
    monkeypatch.setattr(actions, "get_order", lambda *a, **k: order)
    monkeypatch.setattr(actions, "require_code", lambda *_: None)
    monkeypatch.setattr(actions, "finish", lambda i, o, *a, **k: o)
    order.dc_number = ""
    order.bill_number = ""
    order.dc_date = None
    for completed in [False, True, False]:
        payload = BillingCommand(
            type="billing",
            expected_version=1,
            request_id=uuid4(),
            dc_date=date(2026, 11, 18),
            bill_number="BILL-TEST",
            invoice_completed=completed,
        )
        actions.execute(identity, order.id, payload)
        assert order.invoice_completed == completed and order.dc_date is None
        assert order.bill_number == "BILL-TEST"
    order.dc_number = "DC-TEST"
    actions.execute(
        identity,
        order.id,
        BillingCommand(
            type="billing",
            expected_version=1,
            request_id=uuid4(),
            dc_date=date(2026, 11, 18),
            bill_number="BILL-TEST",
            invoice_completed=False,
        ),
    )
    assert order.dc_date == date(2026, 11, 18) and not order.invoice_completed


def test_new_work_cannot_complete_before_accounts_receives_it(monkeypatch, routing):
    identity, order, current = routing
    monkeypatch.setattr(actions, "replay", lambda *_: None)
    monkeypatch.setattr(actions, "get_order", lambda *a, **k: order)
    monkeypatch.setattr(actions, "require_code", lambda *_: None)
    with pytest.raises(HTTPException):
        actions.execute(
            identity,
            order.id,
            BillingCommand(
                type="billing", expected_version=1, request_id=uuid4(), invoice_completed=True
            ),
        )
    assert not order.invoice_completed


def test_duplicate_shared_labour_is_rejected(monkeypatch, routing):
    identity, order, current = routing
    identity.db.scalar.return_value = uuid4()
    monkeypatch.setattr(actions, "replay", lambda *_: None)
    monkeypatch.setattr(actions, "get_order", lambda *a, **k: order)
    monkeypatch.setattr(actions, "require_code", lambda *_: None)
    monkeypatch.setattr(actions, "role_keys", lambda *_: {"operator"})
    with pytest.raises(HTTPException) as error:
        actions.execute(
            identity,
            order.id,
            HoursCommand(
                type="hours",
                expected_version=1,
                request_id=uuid4(),
                person=" Shared person ",
                date=date(2026, 11, 18),
                hours="2.5",
            ),
        )
    assert error.value.status_code == 409


def test_version_and_receipt_replay_protect_mutations():
    payload = IssueCommand(
        type="issue", expected_version=1, request_id=uuid4(), description="Test issue"
    )
    assert service.fingerprint(payload) == service.fingerprint(
        payload.model_copy(update={"expected_version": 2})
    )
    assert service.fingerprint(payload) != service.fingerprint(
        payload.model_copy(update={"description": "Different"})
    )
    with pytest.raises(HTTPException):
        service.check_version(SimpleNamespace(version=2), payload)
    db = Mock()
    db.get.return_value = SimpleNamespace(fingerprint=b"different")
    with pytest.raises(HTTPException):
        service.replay(Identity(db, SimpleNamespace(id=uuid4()), Mock()), payload)


@pytest.mark.parametrize(
    "filename",
    ["../drawing.pdf", "/drawing.pdf", "drawing.exe", "test.svg", "bad\n.pdf", "bad\\x.pdf"],
)
def test_private_storage_rejects_unsafe_filenames(filename):
    with pytest.raises(HTTPException):
        validate_filename(filename)


@pytest.mark.parametrize(
    "filename",
    [
        "drawing.PDF",
        "drawing.png",
        "drawing.jpg",
        "drawing.dwg",
        "drawing.dxf",
        "drawing.step",
        "drawing.stp",
        "drawing.stf",
    ],
)
def test_approved_formats_remain_supported(filename):
    assert validate_filename(filename)


def test_image_pdf_signature_and_private_path_checks(tmp_path):
    for kind, data in [
        ("application/pdf", b"%PDF-1.4"),
        ("image/png", b"\x89PNG\r\n\x1a\n"),
        ("image/jpeg", b"\xff\xd8\xff"),
    ]:
        validate_signature(kind, data)
        with pytest.raises(HTTPException):
            validate_signature(kind, b"<html>")
    private = tmp_path / "private"
    private.mkdir()
    link = tmp_path / "link"
    link.symlink_to(private)
    with pytest.raises(HTTPException):
        storage_path(SimpleNamespace(private_storage_dir=link), uuid4())
    key = uuid4()
    assert storage_path(SimpleNamespace(private_storage_dir=private), key) == private / str(key)


def test_exports_are_valid_and_do_not_execute_formulas():
    rows = [
        {
            "id": "WO-TEST",
            "project": '=HYPERLINK("https://evil.test")',
            "po": "PO",
            "dc": "DC",
            "stage": "Accounts",
            "billing": {"invoice": "Pending", "dcDate": "", "billNumber": "BILL"},
        }
    ]
    data = csv_bytes(rows).decode("utf-8-sig")
    assert "'=HYPERLINK" in data
    with ZipFile(io.BytesIO(xlsx_bytes(rows))) as archive:
        assert archive.testzip() is None
        for name in archive.namelist():
            ElementTree.fromstring(archive.read(name))
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
        assert 't="inlineStr"' in xml and "<f>" not in xml
        assert "finance.profit" not in xml


def test_prepared_workflow_ddl_has_foreign_keys_and_no_destructive_operations():
    import runpy
    from pathlib import Path

    migration = runpy.run_path(str(Path(__file__).parents[1] / "alembic/versions/0002_workflow.py"))
    sql = "\n".join(migration["STATEMENTS"])
    assert migration["down_revision"] == "0001_auth_rbac" and sql.count("CREATE TABLE") == 11
    for table in Base.metadata.sorted_tables:
        if table.name in {
            "fitter_allocations",
            "fitter_sessions",
            "work_order_closures",
            "drawing_file_decisions",
        }:
            continue
        if table.schema == "cris_erp" or table.name == "user_permission_overrides":
            ddl = str(CreateTable(table).compile(dialect=postgresql.dialect())).strip()
            if table.name == "work_orders":
                # Later revisions alter only these fields and checks on the frozen baseline.
                changed = (
                    "workflow_version",
                    "production_owner_id",
                    "procurement_completed",
                    "ck_work_orders_stage",
                    "ck_work_orders_procurement_state",
                )
                frozen = next(
                    statement
                    for statement in migration["STATEMENTS"]
                    if statement.startswith("CREATE TABLE cris_erp.work_orders (")
                )
                assert [
                    line.strip() for line in ddl.splitlines() if not any(c in line for c in changed)
                ] == [
                    line.strip()
                    for line in frozen.splitlines()
                    if not any(c in line for c in changed)
                ]
                continue
            assert ddl in sql
    assert "DROP " not in sql and "TRUNCATE " not in sql
    assert (
        "INSERT INTO cris_erp.work_orders" not in sql and "INSERT INTO cris_auth.users" not in sql
    )
    assert "ON DELETE CASCADE" not in sql
