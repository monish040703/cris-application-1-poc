"""Filtered database records mapped into the existing frontend view model."""

from collections import defaultdict

from sqlalchemy import select

from app.audit import AuditEvent
from app.auth.models import User
from app.auth.sessions import utcnow
from app.rbac.models import Role, UserRole
from app.rbac.permissions import effective_permissions, role_keys
from app.workflow.drawing_decisions import approved_file_ids, decision_history
from app.workflow.models import (
    Assignment,
    DrawingFile,
    DrawingRevision,
    Issue,
    LabourEntry,
    RevisionFile,
    Transfer,
    WorkOrder,
    WorkOrderClosure,
)
from app.workflow.permissions import CAPABILITIES, ROLE_STAGE
from app.workflow.service import visible_query


def iso(value):
    return value.isoformat() if value else None


def attachment(file):
    return {
        "id": str(file.id),
        "name": file.name,
        "size": file.size,
        "type": file.content_type,
        "url": f"/api/v1/work-orders/{file.order_id}/files/{file.id}",
    }


def directory(db):
    roles = {r.id: r for r in db.scalars(select(Role))}
    memberships = defaultdict(list)
    for membership in db.scalars(select(UserRole)):
        role = roles[membership.role_id]
        if role.active:
            memberships[membership.user_id].append(role)
    people = []
    for user in db.scalars(select(User).order_by(User.display_name)):
        known = [r for r in memberships[user.id] if r.key in ROLE_STAGE]
        known.sort(key=lambda r: (r.key != "admin", r.key))
        # Custom-only users have no operational recipient role; explicit user field records this.
        primary = known[0] if known else None
        people.append(
            {
                "id": str(user.id),
                "name": user.display_name,
                "initials": "".join(p[0] for p in user.display_name.split()[:2]).upper(),
                "role": ROLE_STAGE[primary.key] if primary else "Operator",
                "title": primary.name if primary else "No operational role",
                "active": user.active,
                "operational": bool(primary),
                "fitterEligible": any(r.key == "fitter" for r in known),
                "version": user.version,
                "roleIds": [str(r.id) for r in memberships[user.id]],
            }
        )
    return people, roles


def order_views(
    db, orders, *, drawings=True, billing=True, labour=True, drawing_roles=(), drawing_actor=None
):
    ids = [o.id for o in orders]
    groups = {}
    for model in [Assignment, Transfer, DrawingRevision, DrawingFile, LabourEntry, Issue]:
        group = defaultdict(list)
        for row in db.scalars(select(model).where(model.order_id.in_(ids))):
            group[row.order_id].append(row)
        groups[model] = group
    revision_ids = [r.id for rows in groups[DrawingRevision].values() for r in rows]
    links = defaultdict(list)
    for link in db.scalars(select(RevisionFile).where(RevisionFile.revision_id.in_(revision_ids))):
        links[link.revision_id].append(link.file_id)
    history = decision_history(db, revision_ids) if drawings else {}
    files = {f.id: f for rows in groups[DrawingFile].values() for f in rows}
    closures = {}
    closed_ids = [order.id for order in orders if order.stage == "CLOSED"]
    if billing and closed_ids:
        closures = {
            row.order_id: row
            for row in db.scalars(
                select(WorkOrderClosure).where(WorkOrderClosure.order_id.in_(closed_ids))
            )
        }
    result = []
    for o in orders:
        revisions = []
        draft = None
        submitted = [r for r in groups[DrawingRevision][o.id] if r.submitted_at]
        latest = max(submitted, key=lambda row: row.number, default=None)
        full = (
            "admin" in drawing_roles
            or "designer" in drawing_roles
            and o.created_by == drawing_actor
        )
        for r in sorted(groups[DrawingRevision][o.id], key=lambda r: r.number):
            entries = history.get(r.id, {})
            released = (
                approved_file_ids(r, links[r.id], entries)
                if r is latest and o.production_owner_id
                else set()
            )
            items = []
            for file_id in links[r.id] if drawings else ():
                file = files.get(file_id)
                if not file or file.order_id != o.id:
                    continue
                reviewer = full or "designer" in drawing_roles and file.uploaded_by == drawing_actor
                if not reviewer and file_id not in released:
                    continue
                item = attachment(file)
                item["decision"] = (
                    entries[file_id][-1].decision
                    if file_id in entries
                    else "Approved"
                    if not entries and r.decision == "Approved"
                    else "Pending"
                )
                if reviewer:
                    item["decisionHistory"] = [
                        {
                            "decision": entry.decision,
                            "actorId": str(entry.actor_id),
                            "at": iso(entry.at),
                        }
                        for entry in entries.get(file_id, [])
                    ]
                items.append(item)
            if r.submitted_at:
                revisions.append(
                    {
                        "id": str(r.id),
                        "number": r.number,
                        "files": items,
                        "note": r.note if full or "designer" in drawing_roles else "",
                        "submittedBy": str(r.author_id),
                        "at": iso(r.submitted_at),
                        **(
                            {
                                "decision": r.decision,
                                "reviewNote": r.review_note
                                if full or "designer" in drawing_roles
                                else "",
                                "reviewedBy": str(r.reviewed_by),
                                "reviewedAt": iso(r.reviewed_at),
                            }
                            if r.decision
                            else {}
                        ),
                    }
                )
            else:
                draft = {
                    "files": items,
                    "note": r.note,
                    "savedBy": str(r.author_id),
                    "at": iso(r.saved_at),
                }
        view = {
            "id": o.number,
            "recordId": str(o.id),
            "version": o.version,
            "workflowVersion": o.workflow_version,
            "project": o.project,
            "projectType": o.project_type,
            "po": o.po_number,
            "dc": o.dc_number,
            "quantity": float(o.quantity),
            "unit": o.unit,
            "start": iso(o.start_date),
            "due": iso(o.due_date),
            "priority": o.priority,
            "stage": o.stage,
            "qcStatus": (
                "In progress"
                if o.stage == "QC" and o.workflow_version == 2
                else "Completed"
                if o.workflow_version == 2
                and any(
                    t.from_stage == "QC" and t.to_stage == "Production"
                    for t in groups[Transfer][o.id]
                )
                else None
            ),
            "ownerId": str(o.owner_id),
            "productionId": str(o.production_owner_id) if o.production_owner_id else None,
            "procurementCompletedAt": iso(o.procurement_completed_at),
            "procurementCompletedBy": (
                str(o.procurement_completed_by) if o.procurement_completed_by else None
            ),
            "procurementStatus": (
                "Completed"
                if o.procurement_completed_at
                else "In progress"
                if o.stage == "Procurement"
                else "Pending"
                if o.stage == "Production"
                else None
            ),
            "createdBy": str(o.created_by),
            "billingReady": o.billing_ready,
            "revisions": revisions,
            "assignments": [
                {
                    "id": str(a.id),
                    "employeeId": str(a.employee_id),
                    "assignedBy": str(a.assigned_by),
                    "stage": a.stage,
                    "at": iso(a.at),
                    **({"endedAt": iso(a.ended_at)} if a.ended_at else {}),
                }
                for a in sorted(groups[Assignment][o.id], key=lambda a: a.at)
            ],
            "transfers": [
                {
                    "id": str(t.id),
                    "action": t.action,
                    "from": t.from_stage,
                    "to": t.to_stage,
                    "actorId": str(t.actor_id),
                    "fromEmployeeId": str(t.from_employee_id),
                    "recipientId": str(t.recipient_id),
                    "at": iso(t.at),
                    "remarks": t.remarks,
                    "elapsedMinutes": t.elapsed_minutes,
                    "billingReadyBeforeTransfer": t.billing_ready_before,
                }
                for t in sorted(groups[Transfer][o.id], key=lambda t: t.at)
            ],
            "hours": [
                {
                    "id": str(h.id),
                    "person": h.person,
                    "date": iso(h.date),
                    "hours": float(h.hours),
                    "actorId": str(h.actor_id),
                    "at": iso(h.at),
                }
                for h in sorted(groups[LabourEntry][o.id], key=lambda h: h.at)
            ],
            "issues": [
                {
                    "id": str(i.id),
                    "description": i.description,
                    "actorId": str(i.actor_id),
                    "at": iso(i.at),
                }
                for i in sorted(groups[Issue][o.id], key=lambda i: i.at)
            ],
            "billing": {
                "billing": o.billing_handled,
                "dc": o.dc_handled,
                "billed": o.billed,
                "invoice": "Completed" if o.invoice_completed or o.stage == "CLOSED" else "Pending",
                "dcDate": iso(o.dc_date) or "",
                "billNumber": o.bill_number,
                "actorId": str(o.billing_actor) if o.billing_actor else None,
                "at": iso(o.billing_at),
            },
        }
        if final := closures.get(o.id):
            view["closure"] = {
                "invoice": final.invoice_number,
                "dc": final.dc_number,
                "dcDate": iso(final.dc_date),
                "closedBy": str(final.closed_by),
                "closedAt": iso(final.closed_at),
            }
        if not billing:
            view["billing"].update(
                {
                    "dcDate": "",
                    "billNumber": "",
                    "billing": False,
                    "dc": False,
                    "billed": "Not checked",
                    "actorId": None,
                    "at": None,
                }
            )
        if not labour:
            view["hours"] = []
        if draft:
            view["drawingDraft"] = draft
        result.append(view)
    return result


def order_history(db, order):
    view = order_views(db, [order], drawings=False, billing=False, labour=False)[0]
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.target_type == "work_order", AuditEvent.target_id == str(order.id))
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id)
        .limit(200)
    )
    return {
        "assignments": view["assignments"],
        "transfers": view["transfers"],
        "events": [
            {
                "actorId": str(event.actor_id) if event.actor_id else None,
                "category": event.details.get("category", "WORK ORDER"),
                "action": event.action,
                "at": iso(event.occurred_at),
            }
            for event in events
        ],
    }


def workspace(identity):
    db = identity.db
    permissions = effective_permissions(db, identity.user)
    orders = list(
        db.scalars(visible_query(identity).order_by(WorkOrder.created_at.desc()).limit(500))
    )
    people, roles = directory(db)
    grants = {stage: [] for stage in ROLE_STAGE.values()}
    overrides = defaultdict(dict)
    # Current-user UI capabilities use effective access, not primary-role guesses.
    overrides[str(identity.user.id)] = {
        cap: code in permissions for cap, code in CAPABILITIES.items()
    }
    overrides[str(identity.user.id)].update(
        {
            "assign": "fitters.allocate" in permissions,
            "holdApproval": "fitters.hold_decide" in permissions,
            "viewDrawing": "drawings.view" in permissions,
            "viewWork": "work_orders.view" in permissions,
            "edit": "work_orders.edit" in permissions,
            "billing": "billing.complete" in permissions,
            "reforward": False,
            "reportIssue": "issues.report" in permissions
            and "qc" in role_keys(db, identity.user.id),
            "profit": "finance.profit.view" in permissions,
            "netProfit": "finance.net_profit.view" in permissions,
        }
    )
    order_map = {str(o.id): o.number for o in orders}
    events = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.target_type == "work_order", AuditEvent.target_id.in_(order_map))
            .order_by(AuditEvent.occurred_at.desc())
            .limit(200)
        )
    )
    identity.session.last_seen_at = utcnow()
    result = {
        "persistent": True,
        "employees": people,
        "grants": grants,
        "userGrants": dict(overrides),
        "orders": order_views(
            db,
            orders,
            drawings="drawings.view" in permissions,
            drawing_roles=role_keys(db, identity.user.id),
            drawing_actor=identity.user.id,
            billing="billing.view" in permissions,
            labour="labour.view" in permissions,
        ),
        "projects": sorted({o.project for o in orders}),
        "projectTypes": sorted(
            {"Fabrication", "Profile Cutting", "Laser Cutting"} | {o.project_type for o in orders}
        ),
        "units": sorted({"kg", "pieces", "nos", "sets", "metres"} | {o.unit for o in orders}),
        "events": [
            {
                "id": str(e.id),
                "actorId": str(e.actor_id),
                "orderId": order_map[e.target_id],
                "category": e.details.get("category"),
                "title": e.action.replace("work_order.", "Work Order "),
                "detail": "Recorded by the server",
                "at": iso(e.occurred_at),
            }
            for e in events
        ],
        "notice": "",
        "error": False,
        "handledRequests": [],
        "actorId": str(identity.user.id),
        "roles": [
            {
                "id": str(r.id),
                "key": r.key,
                "name": r.name,
                "version": r.version,
                "active": r.active,
            }
            for r in roles.values()
        ],
    }
    db.commit()
    return result
