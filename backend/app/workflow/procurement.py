"""Revised drawing gate and Production/Procurement transactions."""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import exists, func, select

from app.auth.sessions import utcnow
from app.rbac.permissions import role_keys
from app.workflow.actions import latest_revision, record_transfer
from app.workflow.drawing_decisions import approved_file_ids, decision_history
from app.workflow.models import (
    Assignment,
    DrawingFile,
    DrawingFileDecision,
    DrawingRevision,
    RevisionFile,
    WorkOrder,
)
from app.workflow.permissions import STAGE_ROLE
from app.workflow.service import (
    active_recipient,
    actor_assignment,
    finish,
    locked_mutation,
    require_code,
    visible_query,
)


def assigned_order(identity, order_id, command, stage, permission):
    require_code(identity, permission)
    if STAGE_ROLE[stage] not in role_keys(identity.db, identity.user.id):
        raise HTTPException(403, "This action requires the assigned department")
    order, repeated = locked_mutation(identity, order_id, command)
    if repeated:
        return order, None
    if order.stage != stage or order.billing_ready or order.invoice_completed:
        raise HTTPException(409, "Work Order is not eligible at this stage")
    assignment = actor_assignment(identity, order)
    if order.owner_id != identity.user.id or not assignment or assignment.stage != stage:
        raise HTTPException(403, "This Work Order is not assigned to you")
    return order, assignment


def storage_verified(file, db):
    from app.workflow.storage import open_verified

    settings = db.info.get("cad_settings")
    try:
        with open_verified(settings, file):
            return True
    except HTTPException as exc:
        if (
            exc.status_code == 503
            and getattr(settings, "cad_storage_backend", None) == "windows-smb"
        ):
            raise
        return False
    except OSError:
        return False


def require_verified_files(files, order, db):
    if not files or any(
        f.order_id != order.id
        or f.size <= 0
        or len(f.sha256 or b"") != 32
        or not storage_verified(f, db)
        for f in files
    ):
        raise HTTPException(409, "Verified drawing storage and file integrity are required")


def revision_files(db, revision_id):
    return list(
        db.scalars(
            select(DrawingFile)
            .join(RevisionFile, RevisionFile.file_id == DrawingFile.id)
            .where(RevisionFile.revision_id == revision_id)
        )
    )


def verify_revision(db, revision, order):
    files = revision_files(db, revision.id)
    history = decision_history(db, [revision.id])[revision.id]
    approved = approved_file_ids(revision, [file.id for file in files], history)
    require_verified_files([file for file in files if file.id in approved], order, db)


def review_files(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "MD", "drawings.approve")
    if current is None:
        return order
    db = identity.db
    revision = latest_revision(db, order)
    if not revision or revision.id != command.revision_id or not revision.submitted_at:
        raise HTTPException(409, "Review the current submitted drawing revision")
    files = {file.id: file for file in revision_files(db, revision.id)}
    changes = {row.file_id: row.decision for row in command.decisions}
    if not changes.keys() <= files.keys():
        raise HTTPException(422, "Choose files from the current drawing revision")
    approved = [files[id_] for id_, decision in changes.items() if decision == "Approved"]
    if approved:
        require_verified_files(approved, order, db)
    history = decision_history(db, [revision.id])[revision.id]
    decisions = {id_: entries[-1].decision for id_, entries in history.items()}
    # When converting a historical package, only explicit decisions release files.
    decisions.update(changes)
    now = utcnow()
    db.add_all(
        [
            DrawingFileDecision(
                revision_id=revision.id,
                file_id=id_,
                order_version=order.version + 1,
                decision=decision,
                actor_id=identity.user.id,
                at=now,
            )
            for id_, decision in changes.items()
        ]
    )
    revision.decision = "Approved" if "Approved" in decisions.values() else "On Hold"
    revision.reviewed_by, revision.reviewed_at = identity.user.id, now
    return finish(
        identity,
        order,
        command,
        "work_order.drawing_files_reviewed",
        {"category": "DRAWING", "revision_id": str(revision.id), "stage": "MD"},
    )


def submit_drawing(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "Designer", "drawings.upload")
    if current is None:
        return order
    if command.recipient_id is None or command.recipient_id == identity.user.id:
        raise HTTPException(422, "Choose an active MD")
    ids = set(command.file_ids)
    files = list(
        identity.db.scalars(
            select(DrawingFile).where(
                DrawingFile.id.in_(ids),
                DrawingFile.order_id == order.id,
            )
        )
    )
    if len(files) != len(ids):
        raise HTTPException(409, "Drawing package is incomplete or belongs to another Work Order")
    require_verified_files(files, order, identity.db)
    active_recipient(identity.db, command.recipient_id, "MD", lock=True)
    now = utcnow()
    latest_number = identity.db.scalar(
        select(func.max(DrawingRevision.number)).where(
            DrawingRevision.order_id == order.id,
        )
    )
    revision = DrawingRevision(
        id=uuid4(),
        order_id=order.id,
        number=(latest_number or 0) + 1,
        author_id=identity.user.id,
        note=command.note.strip(),
        saved_at=now,
        submitted_at=now,
    )
    identity.db.add(revision)
    identity.db.flush()
    identity.db.add_all([RevisionFile(revision_id=revision.id, file_id=file.id) for file in files])
    record_transfer(
        identity, order, "MD", command.recipient_id, current, "Designer", "Forward", "", now, False
    )
    return finish(
        identity,
        order,
        command,
        "work_order.drawing_submitted",
        {
            "category": "DRAWING",
            "revision_id": str(revision.id),
            "recipient_id": str(command.recipient_id),
            "stage": "MD",
        },
    )


def return_drawing(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "MD", "drawings.approve")
    if current is None:
        return order
    revision = latest_revision(identity.db, order)
    if not revision or revision.id != command.revision_id or order.production_owner_id:
        raise HTTPException(409, "Only the current drawing package can return before Production")
    active_recipient(identity.db, revision.author_id, "Designer", lock=True)
    record_transfer(
        identity,
        order,
        "Designer",
        revision.author_id,
        current,
        "MD",
        "Return",
        "",
        utcnow(),
        False,
    )
    return finish(
        identity,
        order,
        command,
        "work_order.drawing_returned",
        {"category": "DRAWING", "revision_id": str(revision.id), "stage": "Designer"},
    )


def review_drawing(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "MD", "drawings.approve")
    if current is None:
        return order
    revision = latest_revision(identity.db, order)
    if not revision or revision.id != command.revision_id or revision.decision == "Approved":
        raise HTTPException(409, "Review the current pending drawing revision")
    files = revision_files(identity.db, revision.id)
    if len(files) != 1 or decision_history(identity.db, [revision.id])[revision.id]:
        raise HTTPException(409, "Use individual drawing review for this revision")
    if command.approve:
        require_verified_files(files, order, identity.db)
    revision.decision = "Approved" if command.approve else "On Hold"
    revision.review_note = command.note.strip()
    revision.reviewed_by, revision.reviewed_at = identity.user.id, utcnow()
    return finish(
        identity,
        order,
        command,
        "work_order.drawing_approved" if command.approve else "work_order.drawing_held",
        {"category": "DRAWING", "revision_id": str(revision.id), "stage": "MD"},
    )


def forward(identity, order_id, command):
    source = "MD" if command.to == "Production" else "Production"
    order, current = assigned_order(identity, order_id, command, source, "workflow.forward")
    if current is None:
        return order
    if command.recipient_id == identity.user.id:
        raise HTTPException(422, "Choose another employee")
    if source == "MD":
        revision = latest_revision(identity.db, order)
        if (
            not revision
            or revision.decision != "Approved"
            or not (revision.submitted_at and revision.reviewed_by and revision.reviewed_at)
        ):
            raise HTTPException(409, "MD approval of the current verified drawing is required")
        verify_revision(identity.db, revision, order)
    elif order.production_owner_id != identity.user.id or order.procurement_completed_at:
        raise HTTPException(409, "Work Order is not awaiting procurement")
    active_recipient(identity.db, command.recipient_id, command.to, lock=True)
    if source == "MD":
        order.production_owner_id = command.recipient_id
    record_transfer(
        identity,
        order,
        command.to,
        command.recipient_id,
        current,
        source,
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
            "category": "PRODUCTION" if source == "MD" else "PROCUREMENT",
            "recipient_id": str(command.recipient_id),
            "stage": command.to,
        },
    )


def complete(identity, order_id, command):
    order, current = assigned_order(identity, order_id, command, "Procurement", "workflow.forward")
    if current is None:
        return order
    recipient = order.production_owner_id
    if not recipient or recipient == identity.user.id or order.procurement_completed_at:
        raise HTTPException(409, "Work Order cannot return to Production")
    active_recipient(identity.db, recipient, "Production", lock=True)
    now = utcnow()
    order.procurement_completed_at, order.procurement_completed_by = now, identity.user.id
    record_transfer(
        identity, order, "Production", recipient, current, "Procurement", "Return", "", now, False
    )
    return finish(
        identity,
        order,
        command,
        "work_order.procurement_completed",
        {
            "category": "PROCUREMENT",
            "recipient_id": str(recipient),
            "stage": "Production",
        },
    )


def inbox(identity, stage):
    roles = role_keys(identity.db, identity.user.id)
    if "admin" not in roles and STAGE_ROLE[stage] not in roles:
        raise HTTPException(403, "Department access denied")
    query = visible_query(identity).where(WorkOrder.workflow_version == 2)
    if stage == "Production":
        query = query.where(
            WorkOrder.production_owner_id.is_not(None),
            WorkOrder.stage.in_(
                ("Production", "Procurement", "Fitter", "QC", "Accounts", "CLOSED")
            ),
        )
        if "admin" not in roles:
            query = query.where(WorkOrder.production_owner_id == identity.user.id)
    else:
        query = query.where(WorkOrder.stage == "Procurement")
        if "admin" not in roles:
            query = query.where(
                WorkOrder.owner_id == identity.user.id,
                exists().where(
                    Assignment.order_id == WorkOrder.id,
                    Assignment.employee_id == identity.user.id,
                    Assignment.stage == "Procurement",
                    Assignment.ended_at.is_(None),
                ),
            )
    return list(identity.db.scalars(query.order_by(WorkOrder.created_at.desc()).limit(500)))
