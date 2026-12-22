"""Unknown permission codes deny; role copying never grants finance/admin access."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.rbac.models import (
    FinanceGrant,
    Permission,
    Role,
    RolePermission,
    UserPermissionOverride,
    UserRole,
)
from app.workflow.permissions import ORDINARY

ADMIN_CODES = frozenset(
    {
        "users.view",
        "users.edit",
        "roles.view",
        "roles.edit",
        "permissions.view",
        "permissions.edit",
        "finance_grants.edit",
        "audit.view",
        "drawings.approve",
    }
)
FINANCE_VIEW = frozenset({"finance.profit.view", "finance.net_profit.view"})
FINANCE_FUTURE = frozenset(
    {
        "finance.profit.edit",
        "finance.profit.approve",
        "finance.net_profit.edit",
        "finance.net_profit.approve",
    }
)
CATALOG = {
    **dict.fromkeys(ADMIN_CODES, "admin_management"),
    **dict.fromkeys(FINANCE_VIEW, "finance_view"),
    **dict.fromkeys(FINANCE_FUTURE, "finance_future"),
    **dict.fromkeys(ORDINARY, "ordinary"),
}
SEED_ROLES = {
    "admin": "MD / Admin",
    "accountant": "Accountant",
    "designer": "Designer",
    "supervisor": "Supervisor",
    "operator": "Machine Operator",
    "fabricator": "Fabricator / Fitter",
    "qc": "Quality Control",
}


def evaluate_permissions(
    *, active, role_keys, role_codes, individual_views, individual_overrides=None
):
    if not active:
        return frozenset()
    ordinary = {c for c in role_codes if CATALOG.get(c) == "ordinary"}
    for code, allowed in (individual_overrides or {}).items():
        if CATALOG.get(code) == "ordinary":
            if allowed:
                ordinary.add(code)
            else:
                ordinary.discard(code)
    if "admin" in role_keys:
        return frozenset(ordinary) | ADMIN_CODES | FINANCE_VIEW
    return frozenset(ordinary | (set(individual_views) & FINANCE_VIEW))


def role_keys(db: Session, user_id):
    return set(
        db.scalars(
            select(Role.key)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(
                UserRole.user_id == user_id,
                Role.active.is_(True),
            )
        )
    )


def effective_permissions(db: Session, user):
    keys = role_keys(db, user.id)
    codes = db.scalars(
        select(Permission.code)
        .join(
            RolePermission,
            RolePermission.permission_id == Permission.id,
        )
        .join(Role, Role.id == RolePermission.role_id)
        .join(
            UserRole,
            UserRole.role_id == Role.id,
        )
        .where(UserRole.user_id == user.id, Role.active.is_(True))
    )
    views = db.scalars(
        select(Permission.code)
        .join(
            FinanceGrant,
            FinanceGrant.permission_id == Permission.id,
        )
        .where(FinanceGrant.user_id == user.id, FinanceGrant.revoked_at.is_(None))
    )
    overrides = dict(
        db.execute(
            select(Permission.code, UserPermissionOverride.allowed)
            .join(
                UserPermissionOverride,
                UserPermissionOverride.permission_id == Permission.id,
            )
            .where(UserPermissionOverride.user_id == user.id)
        ).all()
    )
    return evaluate_permissions(
        active=user.active,
        role_keys=keys,
        role_codes=set(codes),
        individual_views=set(views),
        individual_overrides=overrides,
    )
