# FastAPI dependency factories declare gates; request logic is executed by FastAPI.
# ruff: noqa: B008
"""Authorized ERP contracts; no mock records or startup schema changes."""

import hashlib
import os
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select

from app.audit import record_event
from app.auth.dependencies import require_ready
from app.auth.sessions import utcnow
from app.rbac.dependencies import require_permission
from app.rbac.permissions import effective_permissions, role_keys
from app.workflow import actions, closure, fitter, procurement, serializers, service
from app.workflow.models import DrawingFile
from app.workflow.schemas import (
    Action,
    CloseOrder,
    CreateOrder,
    DrawingSubmit,
    EditOrder,
    FitterAllocate,
    FitterHoldDecision,
    FitterTimer,
    HoursCommand,
    IntakeForward,
    ManufacturingForward,
    ProcurementComplete,
    QCIssue,
    QCReturn,
    ReturnDrawing,
    ReviewCommand,
    ReviewDrawingFiles,
    TransferCommand,
    WorkOrderMutationResult,
)
from app.workflow.storage import (
    open_upload,
    open_verified,
    validate_filename,
    validate_signature,
)

router = APIRouter(prefix="/api/v1", tags=["work orders"])


@router.get("/workspace")
def workspace(identity=Depends(require_permission("work_orders.view"))):
    return serializers.workspace(identity)


@router.get("/work-orders")
def orders(identity=Depends(require_permission("work_orders.view"))):
    result = serializers.workspace(identity)
    return result["orders"]


@router.get("/work-orders/{order_id}")
def order(order_id: UUID, identity=Depends(require_permission("work_orders.view"))):
    row = service.get_order(identity, order_id)
    permissions = effective_permissions(identity.db, identity.user)
    result = serializers.order_views(
        identity.db,
        [row],
        drawings="drawings.view" in permissions,
        drawing_roles=role_keys(identity.db, identity.user.id),
        drawing_actor=identity.user.id,
        billing="billing.view" in permissions,
        labour="labour.view" in permissions,
    )[0]
    identity.db.commit()
    return result


@router.post("/work-orders", status_code=201)
def create(payload: CreateOrder, identity=Depends(require_permission("work_orders.create"))):
    row = service.create_order(identity, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.patch("/work-orders/{order_id}")
def edit(
    order_id: UUID, payload: EditOrder, identity=Depends(require_permission("work_orders.edit"))
):
    row = service.edit_order(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/forward", response_model=WorkOrderMutationResult)
def forward(
    order_id: UUID,
    payload: IntakeForward | ManufacturingForward,
    identity=Depends(require_permission("workflow.forward")),
):
    if isinstance(payload, IntakeForward):
        handler = actions.forward_intake
    elif payload.to in {"QC", "Accounts"}:
        handler = closure.forward
    else:
        handler = procurement.forward
    row = handler(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/drawings/submit", response_model=WorkOrderMutationResult)
def submit_drawing(
    order_id: UUID, payload: DrawingSubmit, identity=Depends(require_permission("drawings.upload"))
):
    row = procurement.submit_drawing(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/drawings/review", response_model=WorkOrderMutationResult)
def review_drawing(
    order_id: UUID, payload: ReviewCommand, identity=Depends(require_permission("drawings.approve"))
):
    row = procurement.review_drawing(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post(
    "/work-orders/{order_id}/drawings/files/review", response_model=WorkOrderMutationResult
)
def review_drawing_files(
    order_id: UUID,
    payload: ReviewDrawingFiles,
    identity=Depends(require_permission("drawings.approve")),
):
    row = procurement.review_files(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/drawings/return", response_model=WorkOrderMutationResult)
def return_drawing(
    order_id: UUID,
    payload: ReturnDrawing,
    identity=Depends(require_permission("drawings.approve")),
):
    row = procurement.return_drawing(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/procurement/complete", response_model=WorkOrderMutationResult)
def complete_procurement(
    order_id: UUID,
    payload: ProcurementComplete,
    identity=Depends(require_permission("workflow.forward")),
):
    row = procurement.complete(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


def department_orders(identity, stage):
    return serializers.order_views(
        identity.db,
        procurement.inbox(identity, stage),
        drawings=False,
        billing=False,
        labour=False,
    )


@router.get("/production/work-orders")
def production_orders(identity=Depends(require_permission("work_orders.view"))):
    return department_orders(identity, "Production")


@router.get("/procurement/work-orders")
def procurement_orders(identity=Depends(require_permission("work_orders.view"))):
    return department_orders(identity, "Procurement")


@router.get("/qc/work-orders")
def qc_orders(identity=Depends(require_permission("work_orders.view"))):
    return serializers.order_views(
        identity.db, closure.qc_orders(identity), drawings=False, billing=False, labour=False
    )


@router.post("/work-orders/{order_id}/qc/issues", response_model=WorkOrderMutationResult)
def record_qc_issue(
    order_id: UUID,
    payload: QCIssue,
    identity=Depends(require_permission("issues.report")),
):
    row = closure.qc_issue(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/qc/return", response_model=WorkOrderMutationResult)
def return_qc(
    order_id: UUID,
    payload: QCReturn,
    identity=Depends(require_permission("workflow.forward")),
):
    row = closure.qc_return(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/close", response_model=WorkOrderMutationResult)
def close_order(
    order_id: UUID,
    payload: CloseOrder,
    identity=Depends(require_permission("billing.complete")),
):
    row = closure.close(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.get("/work-orders/{order_id}/history")
def order_history(order_id: UUID, identity=Depends(require_permission("work_orders.view"))):
    row = service.get_order(identity, order_id)
    return serializers.order_history(identity.db, row)


@router.get("/fitter/work-orders")
def fitter_orders(identity=Depends(require_permission("work_orders.view"))):
    return fitter.views(identity, "fitter")


@router.get("/production/fitter-work-orders")
def production_fitter_orders(identity=Depends(require_permission("work_orders.view"))):
    return fitter.views(identity, "production")


@router.post("/work-orders/{order_id}/fitter/allocate", response_model=WorkOrderMutationResult)
def fitter_allocate(
    order_id: UUID,
    payload: FitterAllocate,
    identity=Depends(require_permission("fitters.allocate")),
):
    row = fitter.allocate(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/fitter/timer", response_model=WorkOrderMutationResult)
def fitter_timer(
    order_id: UUID,
    payload: FitterTimer,
    identity=Depends(require_permission("fitters.timer")),
):
    row = fitter.timer(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/fitter/hold", response_model=WorkOrderMutationResult)
def fitter_hold(
    order_id: UUID,
    payload: FitterHoldDecision,
    identity=Depends(require_permission("fitters.hold_decide")),
):
    row = fitter.decide_hold(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/fitter/labour", response_model=WorkOrderMutationResult)
def fitter_labour(
    order_id: UUID,
    payload: HoursCommand,
    identity=Depends(require_permission("labour.edit")),
):
    row = fitter.labour(identity, order_id, payload)
    return {"id": row.id, "number": row.number, "version": row.version}


@router.post("/work-orders/{order_id}/actions")
def action(order_id: UUID, payload: Action, identity=Depends(require_ready)):
    if (
        not isinstance(payload, TransferCommand)
        or payload.type != "forward"
        or payload.to != "Designer"
    ):
        raise HTTPException(409, "Action is outside the approved intake workflow")
    row = actions.forward_intake(
        identity, order_id, IntakeForward.model_validate(payload.model_dump())
    )
    return {"id": row.id, "number": row.number, "version": row.version}


def require_drawing_upload(
    request: Request, identity=Depends(require_permission("drawings.upload"))
):
    if not request.app.state.settings.private_cad_enabled:
        raise HTTPException(409, "Connected drawing storage is not enabled")
    return identity


def require_drawing_download(
    request: Request, identity=Depends(require_permission("drawings.view"))
):
    if not request.app.state.settings.private_cad_enabled:
        raise HTTPException(409, "Connected drawing storage is not enabled")
    return identity


@router.post("/work-orders/{order_id}/files", status_code=201)
async def upload(
    order_id: UUID,
    request: Request,
    filename: str = Query(min_length=1, max_length=200),
    identity=Depends(require_drawing_upload),
):
    order = service.get_order(identity, order_id, lock=True)
    # Use the same upload-stage/ownership gates as drawing preparation.

    current = service.actor_assignment(identity, order)
    if not (
        "designer" in role_keys(identity.db, identity.user.id)
        and current
        and current.stage == "Designer"
        and order.owner_id == identity.user.id
    ):
        raise HTTPException(403, "Only the assigned Designer can upload")
    if (
        order.stage != "Designer"
        or order.workflow_version != 2
        or order.production_owner_id
        or order.billing_ready
    ):
        raise HTTPException(409, "This work has already passed drawing approval")
    content_type = validate_filename(filename)
    settings = request.app.state.settings
    file_id = uuid4()
    path = None
    metadata_pending = False
    size = 0
    digest = hashlib.sha256()
    prefix = b""
    try:
        stream, path = open_upload(settings, file_id)
        with stream:
            async for chunk in request.stream():
                size += len(chunk)
                if size > settings.drawing_max_bytes:
                    raise HTTPException(413, "Drawing exceeds upload limit")
                prefix = (prefix + chunk)[:16]
                digest.update(chunk)
                stream.write(chunk)
            stream.flush()
            os.fsync(stream.fileno())
        if size == 0:
            raise HTTPException(422, "Choose a nonempty drawing")
        validate_signature(content_type, prefix)
        file = DrawingFile(
            id=file_id,
            order_id=order.id,
            uploaded_by=identity.user.id,
            name=filename,
            size=size,
            content_type=content_type,
            sha256=digest.digest(),
            at=utcnow(),
        )
        metadata_pending = True
        identity.db.add(file)
        record_event(
            identity.db,
            actor_id=identity.user.id,
            action="work_order.file_uploaded",
            target_type="work_order",
            target_id=order.id,
            at=utcnow(),
        )
        identity.db.commit()
    except BaseException as error:
        # Only clean our new pre-metadata blob. Retain on ambiguous commit outcomes.
        if path is not None and not metadata_pending:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        if isinstance(error, OSError):
            raise HTTPException(503, "Private drawing storage is unavailable") from None
        raise
    return serializers.attachment(file)


@router.get("/work-orders/{order_id}/files/{file_id}")
def download_file(
    order_id: UUID,
    file_id: UUID,
    request: Request,
    identity=Depends(require_drawing_download),
):
    order = service.get_order(identity, order_id)
    file = identity.db.scalar(
        select(DrawingFile).where(DrawingFile.id == file_id, DrawingFile.order_id == order_id)
    )
    if not file:
        raise HTTPException(404, "Drawing not found")
    roles = role_keys(identity.db, identity.user.id)
    if "admin" not in roles and not ("designer" in roles and file.uploaded_by == identity.user.id):
        from app.workflow.drawing_decisions import approved_file_ids, decision_history

        revision = actions.latest_revision(identity.db, order)
        if not revision or not order.production_owner_id:
            raise HTTPException(404, "Drawing not found")
        files = procurement.revision_files(identity.db, revision.id)
        history = decision_history(identity.db, [revision.id])[revision.id]
        if file.id not in approved_file_ids(revision, [row.id for row in files], history):
            raise HTTPException(404, "Drawing not found")
    stream = open_verified(request.app.state.settings, file)
    try:
        name = quote(file.name, safe="")
        content_type, size = file.content_type, file.size
        identity.db.commit()
    except BaseException:
        stream.close()
        raise

    def content():
        with stream:
            while chunk := stream.read(65536):
                yield chunk

    return StreamingResponse(
        content(),
        media_type=content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/reports/work-orders.{format}")
def export(
    format: str,
    order_ids: list[UUID] = Query(default=[]),
    identity=Depends(require_permission("exports.download")),
):
    from app.workflow.reports import csv_bytes, xlsx_bytes

    if format not in {"csv", "xlsx"}:
        raise HTTPException(404, "Report format not found")
    service.require_code(identity, "work_orders.view")
    result = serializers.workspace(identity)
    orders = result["orders"]
    if order_ids:
        requested = {str(value) for value in order_ids}
        if not requested.issubset({o["recordId"] for o in orders}):
            raise HTTPException(404, "Requested work is unavailable")
        orders = [o for o in orders if o["recordId"] in requested]
    content = csv_bytes(orders) if format == "csv" else xlsx_bytes(orders)
    media = (
        "text/csv"
        if format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="cris-work-orders.{format}"',
            "Cache-Control": "no-store",
        },
    )
