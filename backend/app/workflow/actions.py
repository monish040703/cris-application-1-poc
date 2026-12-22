"""Validated workflow commands preserve approval, assignments and invoice invariants."""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from app.auth.models import User
from app.auth.sessions import utcnow
from app.rbac.models import Role, UserRole
from app.rbac.permissions import role_keys
from app.workflow.models import (
    Assignment,
    DrawingFile,
    DrawingRevision,
    Issue,
    LabourEntry,
    RevisionFile,
    Transfer,
)
from app.workflow.permissions import PRODUCTION, ROUTES
from app.workflow.service import (
    active_assignments,
    active_recipient,
    actor_assignment,
    check_version,
    finish,
    get_order,
    locked_mutation,
    replay,
    require_code,
)


def latest_revision(db, order):
    return db.scalar(
        select(DrawingRevision)
        .where(DrawingRevision.order_id == order.id, DrawingRevision.submitted_at.is_not(None))
        .order_by(DrawingRevision.number.desc())
        .limit(1)
    )


def approved(db, order):
    revision = latest_revision(db, order)
    return bool(revision and revision.decision == "Approved")


def route(identity, order, to, recipient_id, *, kind="Forward", note="", enforce=True):
    db, now = identity.db, utcnow()
    current = actor_assignment(identity, order)
    admin = "admin" in role_keys(db, identity.user.id)
    source = current.stage if current else order.stage
    if enforce and not current and not (kind == "Forward" and admin):
        raise HTTPException(403, "This task is not currently assigned to you")
    if kind == "Reforward" and not current:
        raise HTTPException(403, "Only an assigned employee can Reforward")
    if to in PRODUCTION and not approved(db, order):
        raise HTTPException(409, "MD drawing approval is required before production")
    active_recipient(db, recipient_id, to)
    if kind == "Reforward" and recipient_id == identity.user.id:
        raise HTTPException(422, "Select another employee")
    same_author_submission = (
        not enforce and kind == "Forward" and to == "MD" and recipient_id == identity.user.id
    )
    if not same_author_submission and any(
        a.employee_id == recipient_id for a in active_assignments(db, order)
    ):
        raise HTTPException(409, "This employee already has an active task")
    if enforce and kind == "Forward":
        allowed = set(ROUTES.get(source, set()))
        if source == "MD":
            allowed = {"Supervisor"} if approved(db, order) else {"Designer"}
        if source == "Accounts" and order.billing_ready:
            allowed = set()
        if to not in allowed:
            raise HTTPException(
                403, "This Forward route is not permitted; use Reforward when allowed"
            )
        if source == "Supervisor" and to == "Operator":
            require_code(identity, "operators.assign")
        if source == "Designer" and to == "MD":
            raise HTTPException(409, "Submit the drawing revision to MD")
    # An Admin handoff closes only that stage's current main task, not parallel work.
    if not current and admin:
        current = next(
            (
                a
                for a in active_assignments(db, order)
                if a.employee_id == order.owner_id and a.stage == order.stage
            ),
            None,
        )
    previous_ready = order.billing_ready
    historical_production = db.scalar(
        select(Assignment.id)
        .where(
            Assignment.order_id == order.id, Assignment.stage.in_(["Operator", "Fabricator", "QC"])
        )
        .limit(1)
    )
    previous_billing = db.scalar(
        select(Transfer.id)
        .where(Transfer.order_id == order.id, Transfer.billing_ready_before.is_(True))
        .limit(1)
    )
    if kind == "Reforward":
        order.billing_ready = bool(
            to == "Accounts"
            and approved(db, order)
            and (previous_ready or historical_production or previous_billing)
        )
    elif to == "Accounts" and source in {"Operator", "Fabricator", "QC"}:
        order.billing_ready = True
    record_transfer(
        identity, order, to, recipient_id, current, source, kind, note, now, previous_ready
    )


def record_labour(identity, order, command):
    normalized = " ".join(command.person.split()).casefold()
    if not normalized:
        raise HTTPException(422, "Enter the labour name")
    duplicate = identity.db.scalar(
        select(LabourEntry.id).where(
            LabourEntry.order_id == order.id,
            LabourEntry.normalized_person == normalized,
            LabourEntry.date == command.date,
            LabourEntry.hours == command.hours,
        )
    )
    if duplicate:
        raise HTTPException(409, "These shared hours are already recorded")
    identity.db.add(
        LabourEntry(
            id=uuid4(),
            order_id=order.id,
            person=command.person.strip(),
            normalized_person=normalized,
            date=command.date,
            hours=command.hours,
            actor_id=identity.user.id,
            at=utcnow(),
        )
    )


def record_transfer(
    identity, order, to, recipient_id, current, source, kind, note, now, previous_ready
):
    db = identity.db
    if current:
        current.ended_at = now
    order.stage, order.owner_id = to, recipient_id
    db.add(
        Assignment(
            id=uuid4(),
            order_id=order.id,
            employee_id=recipient_id,
            assigned_by=identity.user.id,
            stage=to,
            at=now,
        )
    )
    db.add(
        Transfer(
            id=uuid4(),
            order_id=order.id,
            action=kind,
            from_stage=source,
            to_stage=to,
            actor_id=identity.user.id,
            from_employee_id=current.employee_id if current else identity.user.id,
            recipient_id=recipient_id,
            at=now,
            remarks=note.strip(),
            elapsed_minutes=max(
                0, int((now - (current.at if current else order.created_at)).total_seconds() / 60)
            ),
            billing_ready_before=previous_ready,
        )
    )


def forward_intake(identity, order_id, command):
    require_code(identity, "workflow.forward")
    if "accountant" not in role_keys(identity.db, identity.user.id):
        raise HTTPException(403, "Only an Accountant can forward intake")
    order, repeated = locked_mutation(identity, order_id, command)
    if repeated:
        return order
    if order.stage != "Accounts" or order.billing_ready or order.invoice_completed:
        raise HTTPException(409, "Only Work Orders in Accountant intake can be forwarded")
    current = actor_assignment(identity, order)
    if order.owner_id != identity.user.id or not current or current.stage != "Accounts":
        raise HTTPException(403, "Only the assigned Accountant can forward this Work Order")
    if command.recipient_id == identity.user.id:
        raise HTTPException(422, "Choose another employee")
    active_recipient(identity.db, command.recipient_id, "Designer", lock=True)
    record_transfer(
        identity,
        order,
        "Designer",
        command.recipient_id,
        current,
        "Accounts",
        "Forward",
        command.note,
        utcnow(),
        False,
    )
    return finish(
        identity,
        order,
        command,
        "work_order.forward",
        {
            "recipient_id": str(command.recipient_id),
            "stage": "Designer",
        },
    )


def save_drawing(identity, order, command):
    require_code(identity, "drawings.upload")
    current = actor_assignment(identity, order)
    admin = "admin" in role_keys(identity.db, identity.user.id)
    if not (admin or (current and current.stage == "Designer")):
        raise HTTPException(403, "Only the assigned Designer or MD can prepare drawings")
    if (
        order.stage not in {"Accounts", "Designer", "MD"}
        or approved(identity.db, order)
        or order.billing_ready
    ):
        raise HTTPException(409, "Drawing changes are not allowed after production approval")
    ids = set(command.file_ids)
    files = list(
        identity.db.scalars(
            select(DrawingFile).where(DrawingFile.id.in_(ids), DrawingFile.order_id == order.id)
        )
    )
    if len(files) != len(ids):
        raise HTTPException(422, "Choose uploaded files linked to this Work Order")
    latest = latest_revision(identity.db, order)
    draft = identity.db.scalar(
        select(DrawingRevision).where(
            DrawingRevision.order_id == order.id, DrawingRevision.submitted_at.is_(None)
        )
    )
    if command.type == "drawing" and latest and latest.decision is None:
        raise HTTPException(409, "The current drawing is awaiting MD review")
    if not draft:
        number = (
            identity.db.scalar(
                select(func.coalesce(func.max(DrawingRevision.number), 0)).where(
                    DrawingRevision.order_id == order.id
                )
            )
            + 1
        )
        draft = DrawingRevision(
            id=uuid4(),
            order_id=order.id,
            number=number,
            author_id=identity.user.id,
            saved_at=utcnow(),
            note=command.note.strip(),
        )
        identity.db.add(draft)
        identity.db.flush()
    else:
        draft.author_id, draft.saved_at, draft.note = (
            identity.user.id,
            utcnow(),
            command.note.strip(),
        )
        identity.db.execute(delete(RevisionFile).where(RevisionFile.revision_id == draft.id))
    for file in files:
        identity.db.add(RevisionFile(revision_id=draft.id, file_id=file.id))
    if command.type == "drawing":
        if not command.recipient_id:
            raise HTTPException(422, "Select an MD reviewer")
        active_recipient(identity.db, command.recipient_id, "MD")
        draft.submitted_at = utcnow()
        if command.recipient_id != identity.user.id or order.stage != "MD":
            route(identity, order, "MD", command.recipient_id, note=command.note, enforce=False)
        elif not admin:
            raise HTTPException(403, "Only MD can review their own submission")
    return {"revision_id": str(draft.id)}


def execute(identity, order_id, command):
    previous = replay(identity, command)
    if previous:
        if previous != order_id:
            raise HTTPException(409, "Request belongs to another Work Order")
        return get_order(identity, previous)
    order = get_order(identity, order_id, lock=True)
    check_version(order, command)
    if order.invoice_completed and command.type != "billing":
        raise HTTPException(409, "This Work Order is completed")
    current = actor_assignment(identity, order)
    admin = "admin" in role_keys(identity.db, identity.user.id)
    details = {}
    if command.type in {"forward", "reforward", "assign"}:
        require_code(
            identity, "operators.assign" if command.type == "assign" else f"workflow.{command.type}"
        )
        if command.type == "assign" and (
            command.to != "Operator"
            or not (
                (current and current.stage == "Supervisor")
                or (admin and order.stage == "Supervisor")
            )
        ):
            raise HTTPException(403, "Assign an Operator from approved Supervisor work")
        route(
            identity,
            order,
            command.to,
            command.recipient_id,
            kind="Reforward" if command.type == "reforward" else "Forward",
            note=command.note,
        )
        details = {"recipient_id": str(command.recipient_id), "stage": command.to}
    elif command.type in {"drawing", "saveDrawingDraft"}:
        details = save_drawing(identity, order, command)
    elif command.type == "review":
        require_code(identity, "drawings.approve")
        if not admin:
            raise HTTPException(403, "Only MD can approve drawings")
        revision = latest_revision(identity.db, order)
        if not revision or revision.id != command.revision_id or revision.decision is not None:
            raise HTTPException(409, "Review the current pending revision")
        if not command.approve and not command.note.strip():
            raise HTTPException(422, "Explain the requested changes")
        revision.decision = "Approved" if command.approve else "Changes requested"
        revision.review_note = command.note.strip()
        revision.reviewed_by = identity.user.id
        revision.reviewed_at = utcnow()
        if not command.approve:
            author = identity.db.get(User, revision.author_id)
            keys = role_keys(identity.db, revision.author_id)
            if not author or not author.active or not (keys & {"admin", "designer"}):
                author = identity.db.scalar(
                    select(User)
                    .join(UserRole, UserRole.user_id == User.id)
                    .join(Role, Role.id == UserRole.role_id)
                    .where(User.active.is_(True), Role.key == "designer", Role.active.is_(True))
                    .order_by(User.created_at)
                    .limit(1)
                )
                if not author:
                    raise HTTPException(
                        409, "Activate a Designer before returning the drawing for changes"
                    )
                keys = {"designer"}
            target = "MD" if "admin" in keys else "Designer"
            if author.id != identity.user.id:
                route(identity, order, target, author.id, note=command.note, enforce=False)
        details = {"revision_id": str(revision.id)}
    elif command.type == "hours":
        require_code(identity, "labour.edit")
        if not (admin or role_keys(identity.db, identity.user.id) & {"supervisor", "operator"}):
            raise HTTPException(403, "Labour entry is for Supervisor and Operator")
        record_labour(identity, order, command)
    elif command.type == "issue":
        require_code(identity, "issues.report")
        if not command.description.strip():
            raise HTTPException(422, "Describe the issue")
        identity.db.add(
            Issue(
                id=uuid4(),
                order_id=order.id,
                description=command.description.strip(),
                actor_id=identity.user.id,
                at=utcnow(),
            )
        )
    elif command.type == "billing":
        require_code(identity, "billing.edit")
        if not order.billing_ready or not ((current and current.stage == "Accounts") or admin):
            raise HTTPException(403, "Billing requires work received by Accounts")
        if command.invoice_completed != order.invoice_completed:
            require_code(identity, "billing.complete")
        order.dc_date = command.dc_date if order.dc_number else None
        order.bill_number = command.bill_number.strip()
        order.invoice_completed = command.invoice_completed
        order.billing_handled, order.dc_handled, order.billed = (
            command.billing,
            command.dc,
            command.billed,
        )
        order.billing_actor, order.billing_at = identity.user.id, utcnow()
        details = {"invoice_completed": order.invoice_completed}
    return finish(identity, order, command, "work_order." + command.type, details)
