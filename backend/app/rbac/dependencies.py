# FastAPI resolves dependency defaults; these calls do not execute request logic.
# ruff: noqa: B008
"""Permissions are evaluated using current server-side rows, never client roles."""

from fastapi import Depends, HTTPException

from app.auth.dependencies import require_ready
from app.auth.sessions import require_recent, utcnow
from app.rbac.permissions import effective_permissions, role_keys


def require_permission(code):
    def dependency(identity=Depends(require_ready)):
        if code not in effective_permissions(identity.db, identity.user):
            raise HTTPException(403, "Permission denied")
        return identity

    return dependency


def require_admin(code, *, recent=False):
    def dependency(identity=Depends(require_permission(code))):
        if "admin" not in role_keys(identity.db, identity.user.id):
            raise HTTPException(403, "Admin access required")
        if recent:
            require_recent(identity.session, utcnow())
        return identity

    return dependency
