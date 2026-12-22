"""Admin mutations lock the protected role, recheck authority and audit atomically."""

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.audit import record_event
from app.auth.models import User
from app.auth.passwords import hash_password
from app.auth.service import update_password
from app.auth.sessions import require_recent, revoke_sessions, utcnow
from app.rbac.models import (
    FinanceGrant,
    Permission,
    Role,
    RolePermission,
    UserPermissionOverride,
    UserRole,
)
from app.rbac.permissions import CATALOG, FINANCE_VIEW, effective_permissions, role_keys


def lock_admin(identity, code):
    db = identity.db
    admin = db.scalar(
        select(Role)
        .where(Role.key == "admin")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    actor = db.scalar(
        select(User).where(User.id == identity.user.id).execution_options(populate_existing=True)
    )
    if (
        not admin
        or not actor
        or not actor.active
        or actor.auth_version != identity.session.auth_version
        or actor.must_change_password
        or "admin" not in role_keys(db, actor.id)
        or code not in effective_permissions(db, actor)
    ):
        raise HTTPException(403, "Admin access required")
    require_recent(identity.session, utcnow())
    return admin


def load_target(db, model, target_id):
    row = db.scalar(
        select(model)
        .where(model.id == target_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


def check_version(row, version):
    if row.version != version:
        raise HTTPException(409, "Record changed; reload before saving")


def active_admin_count(db, admin_role_id):
    return db.scalar(
        select(func.count())
        .select_from(User)
        .join(
            UserRole,
            UserRole.user_id == User.id,
        )
        .where(User.active.is_(True), UserRole.role_id == admin_role_id)
    )


def guard_last_admin(db, admin, user, remaining_roles=None, active=None):
    was_admin = user.active and "admin" in role_keys(db, user.id)
    will_active = user.active if active is None else active
    will_admin = (
        admin.id in remaining_roles
        if remaining_roles is not None
        else "admin" in role_keys(db, user.id)
    )
    if was_admin and not (will_active and will_admin) and active_admin_count(db, admin.id) <= 1:
        raise HTTPException(409, "Keep at least one active Admin")


def validated_roles(db, ids):
    ids = set(ids)
    roles = list(db.scalars(select(Role).where(Role.id.in_(ids), Role.active.is_(True))))
    if len(roles) != len(ids):
        raise HTTPException(422, "Choose active roles")
    return roles


def finish(identity, action, target, *, kind="user", details=None):
    now = utcnow()
    identity.session.last_seen_at = now
    record_event(
        identity.db,
        actor_id=identity.user.id,
        action=action,
        target_type=kind,
        target_id=target.id,
        at=now,
        details=details,
    )
    identity.db.commit()


def create_user(identity, payload):
    lock_admin(identity, "users.edit")
    db, now = identity.db, utcnow()
    roles = validated_roles(db, payload.role_ids)
    if db.scalar(select(User.id).where(User.username == payload.username)):
        raise HTTPException(409, "Username already exists")
    if payload.email is not None and db.scalar(
        select(User.id).where(User.normalized_email == payload.email)
    ):
        raise HTTPException(409, "Employee account already exists")
    try:
        encoded = hash_password(payload.initial_password.get_secret_value())
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    user = User(
        id=uuid4(),
        username=payload.username,
        normalized_email=payload.email,
        display_name=payload.display_name.strip(),
        password_hash=encoded,
        active=payload.active,
        must_change_password=True,
        auth_version=1,
        version=1,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(user)
        db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) != "23505":
            raise
        db.rollback()
        raise HTTPException(409, "Username or email already exists") from None
    for role in roles:
        db.add(
            UserRole(
                user_id=user.id, role_id=role.id, assigned_by=identity.user.id, assigned_at=now
            )
        )
    finish(identity, "user.created", user, details={"role_keys": sorted(r.key for r in roles)})
    return user


def reset_user_password(identity, target_id, payload):
    lock_admin(identity, "users.edit")
    if identity.user.id == target_id:
        raise HTTPException(409, "Use your own password change flow")
    user = load_target(identity.db, User, target_id)
    check_version(user, payload.expected_version)
    try:
        update_password(
            identity.db,
            user,
            payload.temporary_password.get_secret_value(),
            utcnow(),
            must_change=True,
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    finish(identity, "user.password_reset", user)


def edit_user(identity, target_id, payload):
    admin = lock_admin(identity, "users.edit")
    user = load_target(identity.db, User, target_id)
    check_version(user, payload.expected_version)
    guard_last_admin(identity.db, admin, user, active=payload.active)
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()
    if payload.active is not None and payload.active != user.active:
        user.active = payload.active
        user.auth_version += 1
        revoke_sessions(identity.db, user.id, utcnow())
    user.version += 1
    user.updated_at = utcnow()
    finish(identity, "user.updated", user, details={"active": user.active, "version": user.version})
    return user


def assign_roles(identity, target_id, payload):
    admin = lock_admin(identity, "users.edit")
    db = identity.db
    user = load_target(db, User, target_id)
    check_version(user, payload.expected_version)
    previous_roles = sorted(role_keys(db, user.id))
    roles = validated_roles(db, payload.role_ids)
    guard_last_admin(db, admin, user, remaining_roles={r.id for r in roles})
    db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    for role in roles:
        db.add(
            UserRole(
                user_id=user.id, role_id=role.id, assigned_by=identity.user.id, assigned_at=utcnow()
            )
        )
    user.version += 1
    user.updated_at = utcnow()
    finish(
        identity,
        "user.roles_changed",
        user,
        details={
            "role_keys": sorted(r.key for r in roles),
            "previous_role_keys": previous_roles,
            "version": user.version,
        },
    )
    return user


def create_role(identity, payload):
    lock_admin(identity, "roles.edit")
    if payload.key == "admin":
        raise HTTPException(403, "Protected role")
    db = identity.db
    if db.scalar(select(Role.id).where((Role.key == payload.key) | (Role.name == payload.name))):
        raise HTTPException(409, "Role already exists")
    role = Role(
        id=uuid4(),
        key=payload.key,
        name=payload.name.strip(),
        active=True,
        protected=False,
        version=1,
    )
    db.add(role)
    finish(identity, "role.created", role, kind="role")
    return role


def edit_role(identity, target_id, payload):
    lock_admin(identity, "roles.edit")
    role = load_target(identity.db, Role, target_id)
    check_version(role, payload.expected_version)
    if role.protected or role.key == "admin":
        raise HTTPException(403, "Protected role")
    role.name, role.active = payload.name.strip(), payload.active
    role.version += 1
    finish(identity, "role.updated", role, kind="role", details={"version": role.version})
    return role


def replace_role_permissions(identity, target_id, payload):
    lock_admin(identity, "permissions.edit")
    db = identity.db
    role = load_target(db, Role, target_id)
    check_version(role, payload.expected_version)
    if role.protected:
        raise HTTPException(403, "Protected role")
    if any(CATALOG.get(code) != "ordinary" for code in payload.codes):
        raise HTTPException(403, "Only ordinary permissions can be assigned to custom roles")
    permissions = list(db.scalars(select(Permission).where(Permission.code.in_(payload.codes))))
    if len(permissions) != len(set(payload.codes)):
        raise HTTPException(422, "Unknown permission")
    previous_codes = sorted(
        db.scalars(
            select(Permission.code)
            .join(
                RolePermission,
                RolePermission.permission_id == Permission.id,
            )
            .where(RolePermission.role_id == role.id)
        )
    )
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for permission in permissions:
        db.add(
            RolePermission(
                role_id=role.id,
                permission_id=permission.id,
                assigned_by=identity.user.id,
                assigned_at=utcnow(),
            )
        )
    role.version += 1
    finish(
        identity,
        "role.permissions_changed",
        role,
        kind="role",
        details={
            "version": role.version,
            "permission_codes": sorted(set(payload.codes)),
            "previous_permission_codes": previous_codes,
        },
    )
    return role


def finance_view(identity, target_id, code, *, revoke=False):
    lock_admin(identity, "finance_grants.edit")
    if code not in FINANCE_VIEW:
        raise HTTPException(403, "Only individual finance viewing grants are supported")
    db, now = identity.db, utcnow()
    user = load_target(db, User, target_id)
    permission = db.scalar(select(Permission).where(Permission.code == code))
    if permission is None:
        raise HTTPException(503, "Permission catalog is unavailable")
    grant = db.scalar(
        select(FinanceGrant)
        .where(
            FinanceGrant.user_id == user.id,
            FinanceGrant.permission_id == permission.id,
            FinanceGrant.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if revoke and grant:
        grant.revoked_at, grant.revoked_by = now, identity.user.id
    elif not revoke and grant is None:
        db.add(
            FinanceGrant(
                id=uuid4(),
                user_id=user.id,
                permission_id=permission.id,
                category="finance_view",
                granted_by=identity.user.id,
                granted_at=now,
            )
        )
    finish(
        identity,
        "finance.view_revoked" if revoke else "finance.view_granted",
        user,
        details={"permission": code},
    )


def set_override(identity, target_id, code, payload):
    lock_admin(identity, "permissions.edit")
    if CATALOG.get(code) != "ordinary":
        raise HTTPException(403, "Only ordinary features can be overridden")
    user = load_target(identity.db, User, target_id)
    check_version(user, payload.expected_version)
    permission = identity.db.scalar(select(Permission).where(Permission.code == code))
    if permission is None:
        raise HTTPException(503, "Permission catalog unavailable")
    previous = identity.db.get(UserPermissionOverride, (user.id, permission.id))
    old_value = previous.allowed if previous else None
    if payload.allowed is None and previous:
        identity.db.delete(previous)
    elif payload.allowed is not None:
        if previous:
            previous.allowed = payload.allowed
            previous.assigned_by, previous.assigned_at = identity.user.id, utcnow()
        else:
            identity.db.add(
                UserPermissionOverride(
                    user_id=user.id,
                    permission_id=permission.id,
                    category="ordinary",
                    allowed=payload.allowed,
                    assigned_by=identity.user.id,
                    assigned_at=utcnow(),
                )
            )
    user.version += 1
    user.updated_at = utcnow()
    finish(
        identity,
        "user.permission_changed",
        user,
        details={"permission": code, "allowed": payload.allowed, "previous_allowed": old_value},
    )
