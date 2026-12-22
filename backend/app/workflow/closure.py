"""Production handoffs, assigned QC work and final Accountant closure."""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import exists, select

from app.auth.sessions import utcnow
from app.rbac.permissions import role_keys
from app.workflow.actions import record_transfer
from app.workflow.models import Assignment, FitterAllocation, Issue, WorkOrder, WorkOrderClosure
from app.workflow.procurement import assigned_order
from app.workflow.service import (
    active_recipient,
    actor_assignment,
    finish,
    locked_mutation,
    require_code,
    visible_query,
)


def require_finished_fitting(db, order):
    allocation = db.get(FitterAllocation, order.id)
    if not order.procurement_completed_at or not allocation or allocation.status != "Completed":
        raise HTTPException(409, "Fitter work must be completed")


def forward(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "Production", "workflow.forward")
    if current is None:
        return order
    if order.production_owner_id != identity.user.id:
        raise HTTPException(403, "Only the original Production assignee can forward")
    require_finished_fitting(identity.db, order)
    if command.recipient_id == identity.user.id:
        raise HTTPException(422, "Choose another employee")
    if command.to == "QC" and identity.db.scalar(
        select(
            exists().where(
                Assignment.order_id == order.id,
                Assignment.stage == "QC",
            )
        )
    ):
        raise HTTPException(409, "QC has already reviewed this Work Order")
    active_recipient(identity.db, command.recipient_id, command.to, lock=True)
    record_transfer(
        identity,
        order,
        command.to,
        command.recipient_id,
        current,
        "Production",
        "Forward",
        command.note,
        utcnow(),
        False,
    )
    order.billing_ready = command.to == "Accounts"
    return finish(
        identity,
        order,
        command,
        "work_order.forward",
        {
            "category": "QC" if command.to == "QC" else "PRODUCTION",
            "stage": command.to,
            "recipient_id": str(command.recipient_id),
        },
    )


def qc_issue(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "QC", "issues.report")
    if current is None:
        return order
    identity.db.add(
        Issue(
            id=uuid4(),
            order_id=order.id,
            description=command.description,
            actor_id=identity.user.id,
            at=utcnow(),
        )
    )
    return finish(identity, order, command, "work_order.qc_issue", {"category": "QC"})


def qc_return(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "QC", "workflow.forward")
    if current is None:
        return order
    require_finished_fitting(identity.db, order)
    recipient = order.production_owner_id
    active_recipient(identity.db, recipient, "Production", lock=True)
    record_transfer(
        identity, order, "Production", recipient, current, "QC", "Return", "", utcnow(), False
    )
    return finish(
        identity,
        order,
        command,
        "work_order.qc_returned",
        {"category": "QC", "stage": "Production", "recipient_id": str(recipient)},
    )


def close(identity, order_id, command):
    require_code(identity, "billing.complete")
    if "accountant" not in role_keys(identity.db, identity.user.id):
        raise HTTPException(403, "Only the assigned Accountant can close a Work Order")
    order, repeated = locked_mutation(identity, order_id, command)
    if repeated:
        return order
    if order.stage != "Accounts" or not order.billing_ready or order.invoice_completed:
        raise HTTPException(409, "Work Order must be forwarded to Accountant before closure")
    current = actor_assignment(identity, order)
    if order.owner_id != identity.user.id or not current or current.stage != "Accounts":
        raise HTTPException(403, "This Work Order is not assigned to you")
    require_finished_fitting(identity.db, order)
    now = utcnow()
    identity.db.add(
        WorkOrderClosure(
            order_id=order.id,
            invoice_number=command.invoice,
            dc_number=command.dc,
            dc_date=command.dc_date,
            closed_by=identity.user.id,
            closed_at=now,
        )
    )
    current.ended_at = now
    order.stage = "CLOSED"
    order.billing_ready = False
    return finish(
        identity,
        order,
        command,
        "work_order.closed",
        {"category": "INVOICE / DC", "stage": "CLOSED"},
    )


def qc_orders(identity):
    roles = role_keys(identity.db, identity.user.id)
    if not roles.intersection({"admin", "qc"}):
        raise HTTPException(403, "Department access denied")
    query = visible_query(identity).where(WorkOrder.workflow_version == 2, WorkOrder.stage == "QC")
    if "admin" not in roles:
        query = query.where(
            WorkOrder.owner_id == identity.user.id,
            exists().where(
                Assignment.order_id == WorkOrder.id,
                Assignment.stage == "QC",
                Assignment.employee_id == identity.user.id,
                Assignment.ended_at.is_(None),
            ),
        )
    return list(identity.db.scalars(query.order_by(WorkOrder.created_at.desc()).limit(500)))
