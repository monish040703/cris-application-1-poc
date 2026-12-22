"""Additive ERP tables. Importing definitions never creates schema or records."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.models import user_fk
from app.models import Base

SCHEMA = "cris_erp"


def order_fk():
    return ForeignKey(f"{SCHEMA}.work_orders.id", ondelete="RESTRICT")


class WorkOrder(Base):
    __tablename__ = "work_orders"
    __table_args__ = (
        CheckConstraint("quantity > 0 AND version >= 1", name="quantity_version"),
        CheckConstraint("due_date >= start_date", name="dates"),
        CheckConstraint("btrim(po_number) <> '' OR btrim(dc_number) <> ''", name="po_or_dc"),
        CheckConstraint(
            "stage IN ('MD','Accounts','Designer','Supervisor','Operator','Fabricator','QC',"
            "'Production','Procurement','Fitter','CLOSED')",
            name="stage",
        ),
        CheckConstraint(
            "(workflow_version = 1 AND stage NOT IN "
            "('Production','Procurement','Fitter','CLOSED')) OR "
            "(workflow_version = 2 AND stage IN "
            "('Accounts','Designer','MD','Production','Procurement','Fitter','QC','CLOSED'))",
            name="workflow_version_stage",
        ),
        CheckConstraint(
            "(procurement_completed_at IS NULL) = (procurement_completed_by IS NULL)"
            " AND (stage NOT IN ('Production','Procurement','Fitter','CLOSED') "
            "OR production_owner_id IS NOT NULL)"
            " AND (procurement_completed_at IS NULL OR stage IN "
            "('Production','Fitter','QC','Accounts','CLOSED'))"
            " AND (stage NOT IN ('Fitter','CLOSED') OR procurement_completed_at IS NOT NULL)"
            " AND (workflow_version <> 2 OR stage <> 'QC' "
            "OR (production_owner_id IS NOT NULL AND procurement_completed_at IS NOT NULL))",
            name="procurement_state",
        ),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[str] = mapped_column(String(80))
    normalized_number: Mapped[str] = mapped_column(String(80), unique=True)
    project: Mapped[str] = mapped_column(String(200))
    project_type: Mapped[str] = mapped_column(String(100))
    po_number: Mapped[str] = mapped_column(String(100))
    dc_number: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[Decimal] = mapped_column(Numeric(16, 3))
    unit: Mapped[str] = mapped_column(String(50))
    start_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    priority: Mapped[str] = mapped_column(String(10))
    stage: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[UUID] = mapped_column(user_fk())
    created_by: Mapped[UUID] = mapped_column(user_fk())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)
    workflow_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    production_owner_id: Mapped[UUID | None] = mapped_column(user_fk())
    procurement_completed_by: Mapped[UUID | None] = mapped_column(user_fk())
    procurement_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    billing_ready: Mapped[bool] = mapped_column(default=False)
    invoice_completed: Mapped[bool] = mapped_column(default=False)
    dc_date: Mapped[date | None] = mapped_column(Date)
    bill_number: Mapped[str] = mapped_column(String(100), default="")
    billing_handled: Mapped[bool] = mapped_column(default=False)
    dc_handled: Mapped[bool] = mapped_column(default=False)
    billed: Mapped[str] = mapped_column(String(20), default="Not checked")
    billing_actor: Mapped[UUID | None] = mapped_column(user_fk())
    billing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NumberCounter(Base):
    __tablename__ = "number_counter"
    __table_args__ = ({"schema": SCHEMA},)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    next_number: Mapped[int]


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    employee_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    assigned_by: Mapped[UUID] = mapped_column(user_fk())
    stage: Mapped[str] = mapped_column(String(20))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    action: Mapped[str] = mapped_column(String(20))
    from_stage: Mapped[str] = mapped_column(String(20))
    to_stage: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[UUID] = mapped_column(user_fk())
    from_employee_id: Mapped[UUID] = mapped_column(user_fk())
    recipient_id: Mapped[UUID] = mapped_column(user_fk())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    remarks: Mapped[str] = mapped_column(String(1500), default="")
    elapsed_minutes: Mapped[int]
    billing_ready_before: Mapped[bool] = mapped_column(default=False)


class DrawingRevision(Base):
    __tablename__ = "drawing_revisions"
    __table_args__ = (UniqueConstraint("order_id", "number"), {"schema": SCHEMA})
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    number: Mapped[int]
    note: Mapped[str] = mapped_column(String(1500))
    author_id: Mapped[UUID] = mapped_column(user_fk())
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str | None] = mapped_column(String(30))
    review_note: Mapped[str | None] = mapped_column(String(1500))
    reviewed_by: Mapped[UUID | None] = mapped_column(user_fk())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DrawingFile(Base):
    __tablename__ = "drawing_files"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    uploaded_by: Mapped[UUID] = mapped_column(user_fk())
    name: Mapped[str] = mapped_column(String(200))
    size: Mapped[int]
    content_type: Mapped[str] = mapped_column(String(100))
    sha256: Mapped[bytes] = mapped_column(LargeBinary)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RevisionFile(Base):
    __tablename__ = "revision_files"
    __table_args__ = {"schema": SCHEMA}
    revision_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.drawing_revisions.id", ondelete="RESTRICT"), primary_key=True
    )
    file_id: Mapped[UUID] = mapped_column(
        ForeignKey(f"{SCHEMA}.drawing_files.id", ondelete="RESTRICT"), primary_key=True
    )


class LabourEntry(Base):
    __tablename__ = "labour_entries"
    __table_args__ = (
        UniqueConstraint("order_id", "normalized_person", "date", "hours"),
        CheckConstraint("hours > 0", name="positive_hours"),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    person: Mapped[str] = mapped_column(String(100))
    normalized_person: Mapped[str] = mapped_column(String(100))
    date: Mapped[date] = mapped_column(Date)
    hours: Mapped[Decimal] = mapped_column(Numeric(8, 3))
    actor_id: Mapped[UUID] = mapped_column(user_fk())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = {"schema": SCHEMA}
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(order_fk(), index=True)
    description: Mapped[str] = mapped_column(String(1500))
    actor_id: Mapped[UUID] = mapped_column(user_fk())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MutationReceipt(Base):
    __tablename__ = "mutation_receipts"
    __table_args__ = {"schema": SCHEMA}
    actor_id: Mapped[UUID] = mapped_column(user_fk(), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    order_id: Mapped[UUID] = mapped_column(order_fk())
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


FITTER_STATUSES = (
    "Not Started",
    "Active",
    "Paused — Work Switched",
    "Hold Approval Pending",
    "On Hold — Approved",
    "Hold Rejected",
    "Completed",
)


class FitterAllocation(Base):
    __tablename__ = "fitter_allocations"
    __table_args__ = (
        CheckConstraint("helpers >= 0", name="helpers"),
        UniqueConstraint("order_id", "fitter_id"),
        CheckConstraint(
            "status IN (" + ",".join(repr(status) for status in FITTER_STATUSES) + ")",
            name="status",
        ),
        {"schema": SCHEMA},
    )
    order_id: Mapped[UUID] = mapped_column(order_fk(), primary_key=True)
    fitter_id: Mapped[UUID] = mapped_column(user_fk(), index=True)
    allocated_by: Mapped[UUID] = mapped_column(user_fk())
    allocated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    helpers: Mapped[int]
    status: Mapped[str] = mapped_column(String(32))
    hold_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hold_decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FitterSession(Base):
    __tablename__ = "fitter_sessions"
    __table_args__ = (
        CheckConstraint("ended_at >= started_at", name="chronology"),
        ForeignKeyConstraint(
            ["order_id", "fitter_id"],
            [f"{SCHEMA}.fitter_allocations.order_id", f"{SCHEMA}.fitter_allocations.fitter_id"],
            ondelete="RESTRICT",
        ),
        Index(
            "uq_fitter_sessions_open_fitter",
            "fitter_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        {"schema": SCHEMA},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(index=True)
    fitter_id: Mapped[UUID]
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkOrderClosure(Base):
    __tablename__ = "work_order_closures"
    __table_args__ = (
        CheckConstraint("btrim(invoice_number) <> '' OR btrim(dc_number) <> ''", name="identifier"),
        CheckConstraint("dc_date IS NULL OR btrim(dc_number) <> ''", name="dc_date"),
        {"schema": SCHEMA},
    )
    order_id: Mapped[UUID] = mapped_column(order_fk(), primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(100))
    dc_number: Mapped[str] = mapped_column(String(100))
    dc_date: Mapped[date | None]
    closed_by: Mapped[UUID] = mapped_column(user_fk())
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DrawingFileDecision(Base):
    __tablename__ = "drawing_file_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["revision_id", "file_id"],
            [f"{SCHEMA}.revision_files.revision_id", f"{SCHEMA}.revision_files.file_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("decision IN ('Approved','Rejected','On Hold')", name="decision"),
        {"schema": SCHEMA},
    )
    revision_id: Mapped[UUID] = mapped_column(primary_key=True)
    file_id: Mapped[UUID] = mapped_column(primary_key=True)
    order_version: Mapped[int] = mapped_column(primary_key=True)
    decision: Mapped[str] = mapped_column(String(12))
    actor_id: Mapped[UUID] = mapped_column(user_fk())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
