# FastAPI resolves dependency defaults; these calls do not execute request logic.
# ruff: noqa: B008
"""Identity, CSRF and recent-auth gates shared by all protected routes."""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import LoginSession, User
from app.auth.sessions import COOKIE, require_recent, resolve_session, utcnow, verify_csrf
from app.db import get_db


@dataclass
class Identity:
    db: Session
    user: User
    session: LoginSession


def auth_settings(request: Request):
    settings = request.app.state.settings
    if not settings.public_app_origin or not settings.auth_throttle_hmac_key:
        raise HTTPException(503, "Authentication is not configured")
    return settings


def check_origin(request, settings):
    if request.headers.get("origin") != settings.public_app_origin:
        raise HTTPException(403, "Request origin not allowed")


def session_context(
    request: Request, db: Session = Depends(get_db), settings=Depends(auth_settings)
):
    now = utcnow()
    row = resolve_session(db, request.cookies.get(COOKIE), now)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        check_origin(request, settings)
        verify_csrf(row, request.headers.get("x-csrf-token"))
    return db, row


def require_user(context=Depends(session_context)):
    db, row = context
    user = (
        db.scalar(
            select(User)
            .where(User.id == row.user_id)
            .execution_options(
                populate_existing=True,
            )
        )
        if row.kind == "authenticated"
        else None
    )
    if user is None or not user.active or row.auth_version != user.auth_version:
        raise HTTPException(401, "Authentication required")
    row.last_seen_at = utcnow()
    return Identity(db, user, row)


def require_ready(identity=Depends(require_user)):
    if identity.user.must_change_password:
        raise HTTPException(403, "Change your password before continuing")
    return identity


def recent_identity(identity=Depends(require_ready)):
    require_recent(identity.session, utcnow())
    return identity
