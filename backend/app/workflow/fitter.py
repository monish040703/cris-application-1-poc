"""Transactional Fitter allocation, work sessions and Hold decisions."""

from fastapi import HTTPException
from sqlalchemy import exists, select, text

from app.audit import record_event
from app.auth.models import User
from app.auth.sessions import utcnow
from app.rbac.permissions import effective_permissions, role_keys
from app.workflow.actions import record_labour, record_transfer
from app.workflow.models import Assignment, FitterAllocation, FitterSession, WorkOrder
from app.workflow.procurement import assigned_order
from app.workflow.serializers import order_views
from app.workflow.service import active_recipient, finish, locked_mutation, require_code

RESUMABLE = {"Paused — Work Switched", "On Hold — Approved", "Hold Rejected"}


def allocate(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "Production", "fitters.allocate")
    if current is None:
        return order
    if (
        not order.procurement_completed_at
        or order.production_owner_id != identity.user.id
        or command.recipient_id == identity.user.id
        or identity.db.get(FitterAllocation, order.id) is not None
    ):
        raise HTTPException(409, "Work Order is not eligible for Fitter allocation")
    active_recipient(identity.db, command.recipient_id, "Fitter", lock=True)
    now = utcnow()
    identity.db.add(
        FitterAllocation(
            order_id=order.id,
            fitter_id=command.recipient_id,
            allocated_by=identity.user.id,
            allocated_at=now,
            helpers=command.helpers,
            status="Not Started",
        )
    )
    record_transfer(
        identity,
        order,
        "Fitter",
        command.recipient_id,
        current,
        "Production",
        "Forward",
        "",
        now,
        False,
    )
    return finish(
        identity,
        order,
        command,
        "fitter.allocated",
        {
            "category": "PRODUCTION",
            "recipient_id": str(command.recipient_id),
            "helpers": command.helpers,
        },
    )


def allocation_for(identity, order):
    allocation = identity.db.get(FitterAllocation, order.id, populate_existing=True)
    if not allocation or order.stage != "Fitter" or allocation.fitter_id != order.owner_id:
        raise HTTPException(409, "Work Order has no active Fitter allocation")
    return allocation


def open_session(db, fitter_id):
    return db.scalar(
        select(FitterSession)
        .where(FitterSession.fitter_id == fitter_id, FitterSession.ended_at.is_(None))
        .execution_options(populate_existing=True)
    )


def start(identity, order, allocation, command):
    starting = command.type == "start"
    if allocation.status not in ({"Not Started"} if starting else RESUMABLE):
        raise HTTPException(409, "Use the available Start or Resume action")
    db = identity.db
    previous = open_session(db, allocation.fitter_id)
    now = utcnow()
    if previous is not None:
        if previous.order_id == order.id:
            raise HTTPException(409, "Work Order timer is already running")
        prior = db.get(WorkOrder, previous.order_id, with_for_update=True, populate_existing=True)
        db.refresh(previous)
        now = utcnow()
        if previous.ended_at is None:
            other = allocation_for(identity, prior)
            now = max(now, previous.started_at)
            previous.ended_at = now
            other.status = "Paused — Work Switched"
            prior.version += 1
            record_event(
                db,
                actor_id=identity.user.id,
                action="fitter.timer_switched",
                target_type="work_order",
                target_id=prior.id,
                at=now,
                details={"category": "FITTER TIMER", "reason": "Automatic Work Order Switch"},
            )
            db.flush()
    allocation.status = "Active"
    db.add(FitterSession(order_id=order.id, fitter_id=allocation.fitter_id, started_at=now))
    action = "fitter.timer_started" if starting else "fitter.timer_resumed"
    return finish(identity, order, command, action, {"category": "FITTER TIMER"})


def timer(identity, order_id, command):
    require_code(identity, "fitters.timer")
    if command.type in {"start", "resume"}:
        identity.db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:fitter_key, 0))"),
            {"fitter_key": f"cris-fitter-timer:{identity.user.id}"},
        )
    order, current = assigned_order(identity, order_id, command, "Fitter", "fitters.timer")
    if current is None:
        return order
    allocation = allocation_for(identity, order)
    if command.type in {"start", "resume"}:
        return start(identity, order, allocation, command)
    session = open_session(identity.db, allocation.fitter_id)
    if allocation.status != "Active" or not session or session.order_id != order.id:
        raise HTTPException(409, "Start or resume this Work Order first")
    now = max(utcnow(), session.started_at)
    session.ended_at = now
    if command.type == "request_hold":
        allocation.status = "Hold Approval Pending"
        allocation.hold_requested_at = now
        allocation.hold_decided_at = None
        return finish(identity, order, command, "fitter.hold_requested", {"category": "HOLD"})
    active_recipient(identity.db, order.production_owner_id, "Production", lock=True)
    allocation.status = "Completed"
    allocation.completed_at = now
    record_transfer(
        identity,
        order,
        "Production",
        order.production_owner_id,
        current,
        "Fitter",
        "Return",
        "",
        now,
        False,
    )
    return finish(identity, order, command, "fitter.completed", {"category": "PRODUCTION"})


def decide_hold(identity, order_id, command):
    require_code(identity, "fitters.hold_decide")
    roles = role_keys(identity.db, identity.user.id)
    order, repeated = locked_mutation(identity, order_id, command)
    if "admin" not in roles and (
        "production" not in roles or order.production_owner_id != identity.user.id
    ):
        raise HTTPException(403, "Only original Production or MD/Admin can decide Hold")
    if repeated:
        return order
    allocation = allocation_for(identity, order)
    if allocation.status != "Hold Approval Pending":
        raise HTTPException(409, "No pending Hold request")
    allocation.status = "On Hold — Approved" if command.approve else "Hold Rejected"
    allocation.hold_decided_at = utcnow()
    action = "fitter.hold_approved" if command.approve else "fitter.hold_rejected"
    return finish(identity, order, command, action, {"category": "HOLD"})


def labour(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "Fitter", "labour.edit")
    if current is None:
        return order
    allocation_for(identity, order)
    record_labour(identity, order, command)
    return finish(identity, order, command, "fitter.labour_recorded", {"category": "LABOUR"})


def read_orders(identity, department):
    db = identity.db
    roles = role_keys(db, identity.user.id)
    if "admin" not in roles and department not in roles:
        raise HTTPException(403, "Department access denied")
    query = (
        select(WorkOrder, FitterAllocation).join(
            FitterAllocation, FitterAllocation.order_id == WorkOrder.id
        )
        if department == "fitter"
        else select(WorkOrder, FitterAllocation)
        .outerjoin(FitterAllocation, FitterAllocation.order_id == WorkOrder.id)
        .where(WorkOrder.procurement_completed_at.is_not(None))
    )
    if department == "fitter":
        query = query.where(
            FitterAllocation.fitter_id == identity.user.id,
            WorkOrder.owner_id == identity.user.id,
            WorkOrder.stage == "Fitter",
            exists().where(
                Assignment.order_id == WorkOrder.id,
                Assignment.employee_id == identity.user.id,
                Assignment.stage == "Fitter",
                Assignment.ended_at.is_(None),
            ),
        )
    elif "admin" not in roles:
        query = query.where(WorkOrder.production_owner_id == identity.user.id)
    return db.execute(query.order_by(WorkOrder.created_at.desc()).limit(500)).all()


def elapsed(sessions, now):
    return sum(
        (max(0, ((row.ended_at or now) - row.started_at).total_seconds()) for row in sessions), 0
    )


def views(identity, department):
    rows = read_orders(identity, department)
    orders = [order for order, _ in rows]
    permissions = effective_permissions(identity.db, identity.user)
    sessions_by_order = {}
    for session in identity.db.scalars(
        select(FitterSession).where(FitterSession.order_id.in_([order.id for order in orders]))
    ):
        sessions_by_order.setdefault(session.order_id, []).append(session)
    data = order_views(
        identity.db,
        orders,
        drawings="drawings.view" in permissions,
        billing=False,
        labour="labour.view" in permissions,
    )
    fitter_ids = {allocation.fitter_id for _, allocation in rows if allocation is not None}
    names = dict(
        identity.db.execute(select(User.id, User.display_name).where(User.id.in_(fitter_ids))).all()
    )
    now = utcnow()
    for (_, allocation), view in zip(rows, data, strict=True):
        view["fitter"] = None
        view["canAllocate"] = (
            allocation is None
            and view["stage"] == "Production"
            and "fitters.allocate" in permissions
            and not view["billingReady"]
        )
        if allocation is not None:
            sessions = sessions_by_order.get(allocation.order_id, [])
            running = any(session.ended_at is None for session in sessions)
            view["fitter"] = {
                "employeeId": allocation.fitter_id,
                "employeeName": names.get(allocation.fitter_id),
                "helpers": allocation.helpers,
                "status": allocation.status,
                "elapsedSeconds": elapsed(sessions, now),
                "running": running,
                "serverTime": now,
                "canComplete": (
                    running and department == "fitter" and "fitters.timer" in permissions
                ),
                "holdRequestedAt": allocation.hold_requested_at,
                "holdDecidedAt": allocation.hold_decided_at,
                "completedAt": allocation.completed_at,
            }
    return data
