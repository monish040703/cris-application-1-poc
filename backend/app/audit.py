"""Append-only application events; successful mutations share their transaction."""

from contextvars import ContextVar
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth.models import SCHEMA, user_fk
from app.models import Base

request_id_context: ContextVar[UUID | None] = ContextVar("audit_request_id", default=None)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(user_fk())
    action: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(20))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[str | None] = mapped_column(String(100), index=True)
    request_id: Mapped[UUID]
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[dict] = mapped_column(JSONB)


ALLOWED_DETAILS = {
    "category",
    "helpers",
    "permission",
    "role_keys",
    "previous_role_keys",
    "permission_codes",
    "previous_permission_codes",
    "active",
    "reason",
    "version",
    "allowed",
    "previous_allowed",
    "stage",
    "recipient_id",
    "revision_id",
    "invoice_completed",
    "work_order_number",
    "previous_employee_id",
    "elapsed_minutes",
}


def record_event(
    db: Session, *, actor_id, action, target_type, target_id, at, outcome="success", details=None
):
    """Allow safe metadata only. Never accept arbitrary request payloads."""
    details = details or {}
    if set(details) - ALLOWED_DETAILS:
        raise ValueError("Unapproved audit detail key")
    db.add(
        AuditEvent(
            id=uuid4(),
            actor_id=actor_id,
            action=action,
            outcome=outcome,
            target_type=target_type,
            target_id=str(target_id) if target_id else None,
            request_id=request_id_context.get() or uuid4(),
            occurred_at=at,
            details=details,
        )
    )
