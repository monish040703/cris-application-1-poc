"""Configurable role membership and explicit finance viewing grants."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.models import SCHEMA, user_fk
from app.models import Base


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint("version >= 1", name="role_version"),
        CheckConstraint("key <> 'admin' OR (protected AND active)", name="admin_protected"),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    protected: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (
        CheckConstraint(
            "category IN ('ordinary','admin_management','finance_view','finance_future')",
            name="permission_category",
        ),
        Index("uq_permission_id_category", "id", "category", unique=True),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str] = mapped_column(String(30))


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": SCHEMA}
    user_id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    role_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.roles.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )
    assigned_by: Mapped[UUID | None] = mapped_column(user_fk())
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = {"schema": SCHEMA}
    role_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.roles.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    permission_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.permissions.id", ondelete="RESTRICT"),
        primary_key=True,
        index=True,
    )
    assigned_by: Mapped[UUID | None] = mapped_column(user_fk())
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FinanceGrant(Base):
    __tablename__ = "user_permission_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["permission_id", "category"],
            [f"{SCHEMA}.permissions.id", f"{SCHEMA}.permissions.category"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("category = 'finance_view'", name="view_only_grant"),
        CheckConstraint(
            "(revoked_at IS NULL AND revoked_by IS NULL) OR "
            "(revoked_at >= granted_at AND revoked_by IS NOT NULL)",
            name="grant_revocation",
        ),
        Index(
            "uq_active_finance_grant",
            "user_id",
            "permission_id",
            unique=True,
            postgresql_where="revoked_at IS NULL",
        ),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    permission_id: Mapped[UUID]
    category: Mapped[str] = mapped_column(String(30), default="finance_view")
    granted_by: Mapped[UUID] = mapped_column(user_fk())
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[UUID | None] = mapped_column(user_fk())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserPermissionOverride(Base):
    __tablename__ = "user_permission_overrides"
    __table_args__ = (
        ForeignKeyConstraint(
            ["permission_id", "category"],
            [f"{SCHEMA}.permissions.id", f"{SCHEMA}.permissions.category"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("category = 'ordinary'", name="ordinary_override"),
        {"schema": SCHEMA},
    )
    user_id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    permission_id: Mapped[UUID] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(30), default="ordinary")
    allowed: Mapped[bool]
    assigned_by: Mapped[UUID] = mapped_column(user_fk())
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
