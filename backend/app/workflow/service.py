"""Work Order access, version checks, idempotency and transactional changes."""

import hashlib
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import exists, select

from app.audit import record_event
from app.auth.models import User
from app.auth.sessions import utcnow
from app.rbac.permissions import effective_permissions, role_keys
from app.workflow.models import Assignment, MutationReceipt, NumberCounter, WorkOrder
from app.workflow.permissions import STAGE_ROLE


def require_code(identity, code):
    if code not in effective_permissions(identity.db, identity.user):
        raise HTTPException(403, "Permission denied")


def visible_query(identity):
    query = select(WorkOrder)
    if "work_orders.view_all" not in effective_permissions(identity.db, identity.user):
        query = query.where(
            (WorkOrder.created_by == identity.user.id)
            | exists().where(
                Assignment.order_id == WorkOrder.id, Assignment.employee_id == identity.user.id
            )
        )
    return query


def get_order(identity, order_id, *, lock=False):
    require_code(identity, "work_orders.view")
    query = visible_query(identity).where(WorkOrder.id == order_id)
    if lock:
        query = query.with_for_update()
    order = identity.db.scalar(query.execution_options(populate_existing=True))
    if not order:
        raise HTTPException(404, "Work Order not found")
    return order


def fingerprint(payload):
    return hashlib.sha256(payload.model_dump_json(exclude={"expected_version"}).encode()).digest()


def replay(identity, payload):
    receipt = identity.db.get(MutationReceipt, (identity.user.id, payload.request_id))
    if receipt:
        if receipt.fingerprint != fingerprint(payload):
            raise HTTPException(409, "This request ID was used for different data")
        return receipt.order_id
    return None


def finish(identity, order, payload, action, details=None):
    now = utcnow()
    order.version += 1
    identity.session.last_seen_at = now
    identity.db.add(
        MutationReceipt(
            actor_id=identity.user.id,
            request_id=payload.request_id,
            order_id=order.id,
            fingerprint=fingerprint(payload),
            at=now,
        )
    )
    record_event(
        identity.db,
        actor_id=identity.user.id,
        action=action,
        target_type="work_order",
        target_id=order.id,
        at=now,
        details={"version": order.version, "work_order_number": order.number, **(details or {})},
    )
    identity.db.commit()
    return order


def check_version(order, payload):
    if order.version != payload.expected_version:
        raise HTTPException(409, "Work Order changed. Reload before saving.")


def active_assignments(db, order):
    return list(
        db.scalars(
            select(Assignment).where(Assignment.order_id == order.id, Assignment.ended_at.is_(None))
        )
    )


def actor_assignment(identity, order):
    keys = role_keys(identity.db, identity.user.id)
    return next(
        (
            a
            for a in active_assignments(identity.db, order)
            if a.employee_id == identity.user.id and STAGE_ROLE.get(a.stage) in keys
        ),
        None,
    )


def active_recipient(db, recipient_id, stage, *, lock=False):
    query = select(User).where(User.id == recipient_id, User.active.is_(True))
    if lock:
        query = query.with_for_update(read=True)
    person = db.scalar(query)
    if not person or STAGE_ROLE.get(stage) not in role_keys(db, recipient_id):
        raise HTTPException(422, "Choose an active employee in the selected role")
    return person


def create_order(identity, payload):
    require_code(identity, "work_orders.create")
    if "accountant" not in role_keys(identity.db, identity.user.id):
        raise HTTPException(403, "Only an Accountant can create a Work Order")
    db, now = identity.db, utcnow()
    counter = db.scalar(select(NumberCounter).where(NumberCounter.id == 1).with_for_update())
    if not counter:
        raise HTTPException(503, "Work Order numbering is not configured")
    previous = replay(identity, payload)
    if previous:
        return get_order(identity, previous)
    number = (payload.workOrderNumber or f"WO-{counter.next_number}").strip()
    if not number:
        raise HTTPException(422, "Enter a Work Order number")
    while db.scalar(select(WorkOrder.id).where(WorkOrder.normalized_number == number.casefold())):
        if payload.workOrderNumber is not None:
            raise HTTPException(409, "Work Order number already exists")
        counter.next_number += 1
        number = f"WO-{counter.next_number}"
    counter.next_number += 1
    order = WorkOrder(
        id=uuid4(),
        number=number,
        normalized_number=number.casefold(),
        project=payload.project,
        project_type=payload.projectType,
        po_number=payload.po,
        dc_number=payload.dc,
        quantity=payload.quantity,
        unit=payload.unit,
        start_date=payload.start,
        due_date=payload.due,
        priority=payload.priority,
        stage="Accounts",
        owner_id=identity.user.id,
        created_by=identity.user.id,
        created_at=now,
        version=1,
        workflow_version=2,
        billing_ready=False,
        invoice_completed=False,
    )
    db.add(order)
    db.flush()
    db.add(
        Assignment(
            id=uuid4(),
            order_id=order.id,
            employee_id=identity.user.id,
            assigned_by=identity.user.id,
            stage="Accounts",
            at=now,
        )
    )
    return finish(identity, order, payload, "work_order.created")


def locked_mutation(identity, order_id, payload):
    order = get_order(identity, order_id, lock=True)
    previous = replay(identity, payload)
    if previous is not None:
        if previous != order_id:
            raise HTTPException(409, "Request belongs to another Work Order")
        return order, True
    check_version(order, payload)
    if order.stage == "CLOSED":
        raise HTTPException(409, "Closed Work Orders are read-only")
    if order.workflow_version != 2:
        raise HTTPException(409, "Historical Work Orders are read-only")
    return order, False


def edit_order(identity, order_id, payload):
    require_code(identity, "work_orders.edit")
    order, repeated = locked_mutation(identity, order_id, payload)
    if repeated:
        return order
    if order.stage not in {"Accounts", "Designer"} or order.invoice_completed:
        raise HTTPException(409, "Work Order cannot be edited at this stage")
    if "admin" not in role_keys(identity.db, identity.user.id) and (
        order.owner_id != identity.user.id or not actor_assignment(identity, order)
    ):
        raise HTTPException(403, "Only the current assignee or Admin can edit this work")
    order.project, order.project_type = payload.project, payload.projectType
    order.po_number, order.dc_number = payload.po, payload.dc
    order.quantity, order.unit = payload.quantity, payload.unit
    order.start_date, order.due_date, order.priority = payload.start, payload.due, payload.priority
    if not order.dc_number:
        order.dc_date = None
    return finish(identity, order, payload, "work_order.updated")
