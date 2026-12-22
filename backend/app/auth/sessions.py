"""Opaque bearer/CSRF tokens are returned once; only digests are persisted."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update

from app.auth.models import LoginSession

COOKIE = "__Host-cris_session"
IDLE = timedelta(minutes=30)
ABSOLUTE = timedelta(hours=12)
PRELOGIN = timedelta(minutes=10)
RECENT = timedelta(minutes=5)


def utcnow():
    return datetime.now(UTC)


def digest(value: str):
    return hashlib.sha256(value.encode()).digest()


def new_token():
    return secrets.token_urlsafe(32)


def session_valid(row, now):
    return (
        row.revoked_at is None and now < row.absolute_expires_at and now < row.last_seen_at + IDLE
    )


def create_session(db, now, user=None, absolute_deadline=None):
    token, csrf = new_token(), new_token()
    row = LoginSession(
        id=uuid4(),
        token_hash=digest(token),
        csrf_token_hash=digest(csrf),
        kind="authenticated" if user else "prelogin",
        user_id=user.id if user else None,
        auth_version=user.auth_version if user else None,
        created_at=now,
        last_seen_at=now,
        absolute_expires_at=absolute_deadline or now + (ABSOLUTE if user else PRELOGIN),
        reauthenticated_at=now if user else None,
    )
    db.add(row)
    return row, token, csrf


def resolve_session(db, token, now):
    if not token or len(token) != 43:
        raise HTTPException(401, "Authentication required")
    row = db.scalar(
        select(LoginSession).where(LoginSession.token_hash == digest(token)).with_for_update()
    )
    if row is None or not session_valid(row, now):
        raise HTTPException(401, "Authentication required")
    return row


def verify_csrf(row, value):
    if not value or len(value) != 43 or not hmac.compare_digest(row.csrf_token_hash, digest(value)):
        raise HTTPException(403, "Invalid request token")


def require_recent(row, now):
    if row.reauthenticated_at is None or now >= row.reauthenticated_at + RECENT:
        raise HTTPException(403, "Please reauthenticate")


def revoke_sessions(db, user_id, now):
    db.execute(
        update(LoginSession)
        .where(
            LoginSession.user_id == user_id,
            LoginSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


def set_cookie(response, token):
    response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite="lax", path="/")
    response.headers["Cache-Control"] = "no-store"


def clear_cookie(response):
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax", path="/")
