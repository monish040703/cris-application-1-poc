# FastAPI resolves dependency defaults; these calls do not execute request logic.
# ruff: noqa: B008
"""Authentication HTTP contracts; all mutations validate Origin and CSRF."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import recovery, service
from app.auth.dependencies import (
    auth_settings,
    require_user,
    session_context,
)
from app.auth.schemas import (
    ChangePasswordRequest,
    EmailRequest,
    LoginRequest,
    PasswordRequest,
    ResetRequest,
    UserView,
)
from app.auth.sessions import (
    COOKIE,
    clear_cookie,
    create_session,
    digest,
    new_token,
    resolve_session,
    set_cookie,
    utcnow,
)
from app.auth.throttle import throttle
from app.db import get_db
from app.rbac.permissions import effective_permissions, role_keys

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


def user_view(db, user):
    return UserView(
        id=user.id,
        username=user.username,
        email=user.normalized_email,
        display_name=user.display_name,
        active=user.active,
        must_change_password=user.must_change_password,
        version=user.version,
        roles=sorted(role_keys(db, user.id)),
        permissions=sorted(effective_permissions(db, user)),
    )


@router.get("/csrf")
def csrf(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings=Depends(auth_settings),
):
    now = utcnow()
    # Bound anonymous row creation, even when an attacker discards cookies.
    throttle(db, settings, request, "csrf", "anonymous", now, account_limit=10000, ip_limit=60)
    try:
        row = resolve_session(db, request.cookies.get(COOKIE), now)
    except HTTPException:
        row, token, value = create_session(db, now)
        set_cookie(response, token)
    else:
        value = new_token()
        row.csrf_token_hash = digest(value)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": value}


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    context=Depends(session_context),
    settings=Depends(auth_settings),
):
    db, row = context
    user, token, csrf_value = service.login(db, row, payload, request, settings)
    set_cookie(response, token)
    return {"user": user_view(db, user), "csrf_token": csrf_value}


@router.get("/me", response_model=UserView)
def me(response: Response, identity=Depends(require_user)):
    identity.session.last_seen_at = utcnow()
    result = user_view(identity.db, identity.user)
    identity.db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/logout", status_code=204)
def logout(response: Response, identity=Depends(require_user)):
    now = utcnow()
    identity.session.revoked_at = now
    record_event(
        identity.db,
        actor_id=identity.user.id,
        action="session.logout",
        target_type="session",
        target_id=identity.session.id,
        at=now,
    )
    identity.db.commit()
    clear_cookie(response)


@router.post("/reauthenticate")
def reauthenticate(
    payload: PasswordRequest,
    request: Request,
    response: Response,
    identity=Depends(require_user),
    settings=Depends(auth_settings),
):
    token, csrf_value = service.reauthenticate(
        identity,
        payload.password.get_secret_value(),
        request,
        settings,
    )
    set_cookie(response, token)
    return {"csrf_token": csrf_value}


@router.post("/change-password", status_code=204)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    identity=Depends(require_user),
    settings=Depends(auth_settings),
):
    service.change_password(identity, payload, request, settings)
    clear_cookie(response)


@router.post("/recovery/request", status_code=202)
def request_recovery(
    payload: EmailRequest,
    request: Request,
    context=Depends(session_context),
    settings=Depends(auth_settings),
):
    return recovery.request_recovery(context[0], payload, request, settings)


@router.post("/recovery/confirm", status_code=204)
def confirm_recovery(
    payload: ResetRequest,
    request: Request,
    response: Response,
    context=Depends(session_context),
    settings=Depends(auth_settings),
):
    recovery.confirm_recovery(context[0], context[1], payload, request, settings)
    clear_cookie(response)
