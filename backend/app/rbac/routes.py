# FastAPI resolves dependency defaults; these calls do not execute request logic.
# ruff: noqa: B008
"""Admin-only access management. Every handler has an explicit authorization gate."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select

from app.audit import AuditEvent
from app.auth.dependencies import auth_settings
from app.auth.recovery import request_recovery
from app.auth.routes import user_view
from app.auth.schemas import EmailRequest, UserView
from app.auth.sessions import utcnow
from app.rbac import service
from app.rbac.dependencies import require_admin
from app.rbac.models import Permission, Role
from app.rbac.schemas import (
    AdminPasswordReset,
    CreateRole,
    CreateUser,
    EditRole,
    EditUser,
    FinanceGrantRequest,
    MembershipRequest,
    OverrideRequest,
    PermissionRequest,
)

router = APIRouter(prefix="/api/v1", tags=["access management"])


def role_view(role):
    return {
        "id": role.id,
        "key": role.key,
        "name": role.name,
        "active": role.active,
        "protected": role.protected,
        "version": role.version,
    }


def finish_read(identity, response):
    identity.session.last_seen_at = utcnow()
    identity.db.commit()
    response.headers["Cache-Control"] = "no-store"


@router.get("/users", response_model=list[UserView])
def users(
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    identity=Depends(require_admin("users.view")),
):
    from app.auth.models import User

    rows = identity.db.scalars(select(User).order_by(User.id).offset(offset).limit(limit))
    result = [user_view(identity.db, row) for row in rows]
    finish_read(identity, response)
    return result


@router.post("/users", response_model=UserView, status_code=201)
def create_user(payload: CreateUser, identity=Depends(require_admin("users.edit", recent=True))):
    return user_view(identity.db, service.create_user(identity, payload))


@router.patch("/users/{user_id}", response_model=UserView)
def edit_user(
    user_id: UUID, payload: EditUser, identity=Depends(require_admin("users.edit", recent=True))
):
    return user_view(identity.db, service.edit_user(identity, user_id, payload))


@router.put("/users/{user_id}/roles", response_model=UserView)
def assign_roles(
    user_id: UUID,
    payload: MembershipRequest,
    identity=Depends(require_admin("users.edit", recent=True)),
):
    return user_view(identity.db, service.assign_roles(identity, user_id, payload))


@router.get("/roles")
def roles(
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    identity=Depends(require_admin("roles.view")),
):
    result = [
        role_view(r)
        for r in identity.db.scalars(select(Role).order_by(Role.key).offset(offset).limit(limit))
    ]
    finish_read(identity, response)
    return result


@router.post("/roles", status_code=201)
def create_role(payload: CreateRole, identity=Depends(require_admin("roles.edit", recent=True))):
    return role_view(service.create_role(identity, payload))


@router.patch("/roles/{role_id}")
def edit_role(
    role_id: UUID, payload: EditRole, identity=Depends(require_admin("roles.edit", recent=True))
):
    return role_view(service.edit_role(identity, role_id, payload))


@router.put("/roles/{role_id}/permissions")
def permissions(
    role_id: UUID,
    payload: PermissionRequest,
    identity=Depends(require_admin("permissions.edit", recent=True)),
):
    return role_view(service.replace_role_permissions(identity, role_id, payload))


@router.get("/permissions")
def catalog(response: Response, identity=Depends(require_admin("permissions.view"))):
    result = [
        {"code": p.code, "category": p.category}
        for p in identity.db.scalars(select(Permission).order_by(Permission.code))
    ]
    finish_read(identity, response)
    return result


@router.post("/users/{user_id}/finance-view-grants", status_code=204)
def grant_finance(
    user_id: UUID,
    payload: FinanceGrantRequest,
    identity=Depends(require_admin("finance_grants.edit", recent=True)),
):
    service.finance_view(identity, user_id, payload.permission_code)


@router.delete("/users/{user_id}/finance-view-grants/{permission_code}", status_code=204)
def revoke_finance(
    user_id: UUID,
    permission_code: str,
    identity=Depends(require_admin("finance_grants.edit", recent=True)),
):
    service.finance_view(identity, user_id, permission_code, revoke=True)


@router.get("/audit-events")
def events(
    response: Response,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    identity=Depends(require_admin("audit.view")),
):
    rows = identity.db.scalars(
        select(AuditEvent)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id)
        .offset(offset)
        .limit(limit)
    )
    result = [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "action": r.action,
            "outcome": r.outcome,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "request_id": r.request_id,
            "occurred_at": r.occurred_at,
            "details": r.details,
        }
        for r in rows
    ]
    finish_read(identity, response)
    return result


@router.post("/users/{user_id}/password-reset", status_code=204)
def reset_user_password(
    user_id: UUID,
    payload: AdminPasswordReset,
    identity=Depends(require_admin("users.edit", recent=True)),
):
    service.reset_user_password(identity, user_id, payload)


@router.post("/users/{user_id}/recovery", status_code=202)
def employee_recovery(
    user_id: UUID,
    request: Request,
    identity=Depends(require_admin("users.edit", recent=True)),
    settings=Depends(auth_settings),
):
    from app.audit import record_event
    from app.auth.models import User

    service.lock_admin(identity, "users.edit")
    user = service.load_target(identity.db, User, user_id)
    if user.normalized_email is None:
        raise HTTPException(409, "This employee has no recovery email")
    record_event(
        identity.db,
        actor_id=identity.user.id,
        action="user.recovery_initiated",
        target_type="user",
        target_id=user.id,
        at=utcnow(),
    )
    return request_recovery(
        identity.db, EmailRequest(email=user.normalized_email), request, settings
    )


@router.get("/roles/{role_id}/permissions")
def role_permission_codes(role_id: UUID, identity=Depends(require_admin("permissions.view"))):
    from app.rbac.models import RolePermission

    return list(
        identity.db.scalars(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
        )
    )


@router.get("/users/{user_id}/permissions")
def employee_permission_codes(user_id: UUID, identity=Depends(require_admin("permissions.view"))):
    from app.rbac.models import UserPermissionOverride

    return [
        {"code": code, "allowed": allowed}
        for code, allowed in identity.db.execute(
            select(Permission.code, UserPermissionOverride.allowed)
            .join(UserPermissionOverride, UserPermissionOverride.permission_id == Permission.id)
            .where(UserPermissionOverride.user_id == user_id)
        ).all()
    ]


@router.put("/users/{user_id}/permissions/{code}", status_code=204)
def employee_permission(
    user_id: UUID,
    code: str,
    payload: OverrideRequest,
    identity=Depends(require_admin("permissions.edit", recent=True)),
):
    service.set_override(identity, user_id, code, payload)
