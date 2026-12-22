"""Strict, actor-free HTTP inputs with explicit optimistic versions."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.auth.schemas import StrictRequest

Stage = Literal["MD", "Accounts", "Designer", "Supervisor", "Operator", "Fabricator", "QC"]


class OrderFields(StrictRequest):
    project: str = Field(min_length=1, max_length=200)
    po: str = Field(default="", max_length=100)
    dc: str = Field(default="", max_length=100)
    projectType: str = Field(min_length=1, max_length=100)
    quantity: Decimal = Field(gt=0, max_digits=16, decimal_places=3)
    unit: str = Field(min_length=1, max_length=50)
    start: date
    due: date
    priority: Literal["Regular", "Urgent"]

    @field_validator("project", "po", "dc", "projectType", "unit")
    @classmethod
    def trim(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def business_fields(self):
        if not self.project or not self.projectType or not self.unit or not (self.po or self.dc):
            raise ValueError("Project/type/unit and PO or DC are required")
        if self.due < self.start:
            raise ValueError("Due date cannot precede start date")
        return self


class CreateOrder(OrderFields):
    workOrderNumber: str | None = Field(default=None, min_length=1, max_length=80)
    request_id: UUID


class EditOrder(OrderFields):
    expected_version: int = Field(ge=1)
    request_id: UUID


class Command(StrictRequest):
    expected_version: int = Field(ge=1)
    request_id: UUID


class TransferCommand(Command):
    type: Literal["forward", "reforward", "assign"]
    recipient_id: UUID
    to: Stage
    note: str = Field(default="", max_length=1500)


class IntakeForward(TransferCommand):
    type: Literal["forward"] = "forward"
    to: Literal["Designer"] = "Designer"


class ManufacturingForward(Command):
    type: Literal["forward"] = "forward"
    to: Literal["Production", "Procurement", "QC", "Accounts"]
    recipient_id: UUID
    note: str = Field(default="", max_length=1500)


class ProcurementComplete(Command):
    type: Literal["procurement_complete"] = "procurement_complete"


class DrawingCommand(Command):
    type: Literal["drawing", "saveDrawingDraft"]
    file_ids: list[UUID] = Field(min_length=1, max_length=500)
    recipient_id: UUID | None = None
    note: str = Field(default="", max_length=1500)


class DrawingSubmit(DrawingCommand):
    type: Literal["drawing"] = "drawing"
    recipient_id: UUID


class WorkOrderMutationResult(StrictRequest):
    id: UUID
    number: str
    version: int


class ReviewCommand(Command):
    type: Literal["review"]
    revision_id: UUID
    approve: bool
    note: str = Field(default="", max_length=1500)


class HoursCommand(Command):
    type: Literal["hours"]
    person: str = Field(min_length=1, max_length=100)
    date: date
    hours: Decimal = Field(gt=0, max_digits=8, decimal_places=3)


class IssueCommand(Command):
    type: Literal["issue"]
    description: str = Field(min_length=1, max_length=1500)


class BillingCommand(Command):
    type: Literal["billing"]
    dc_date: date | None = None
    bill_number: str = Field(default="", max_length=100)
    invoice_completed: bool
    billing: bool = False
    dc: bool = False
    billed: Literal["Not checked", "Yes", "No"] = "Not checked"


Action = Annotated[
    TransferCommand | DrawingCommand | ReviewCommand | HoursCommand | IssueCommand | BillingCommand,
    Field(discriminator="type"),
]


class FitterAllocate(Command):
    type: Literal["fitter_allocate"] = "fitter_allocate"
    recipient_id: UUID
    helpers: int = Field(strict=True, ge=0, le=2147483647)


class FitterTimer(Command):
    type: Literal["start", "resume", "request_hold", "complete"]


class FitterHoldDecision(Command):
    type: Literal["fitter_hold_decision"] = "fitter_hold_decision"
    approve: bool = Field(strict=True)


class QCIssue(IssueCommand):
    description: str = Field(min_length=1, max_length=1500)

    @field_validator("description")
    @classmethod
    def strip_description(cls, value):
        if not value.strip():
            raise ValueError("Enter the QC finding")
        return value.strip()


class QCReturn(Command):
    type: Literal["qc_return"] = "qc_return"


class CloseOrder(Command):
    type: Literal["close"] = "close"
    invoice: str = Field(default="", max_length=100)
    dc: str = Field(default="", max_length=100)
    dc_date: date | None = None

    @field_validator("invoice", "dc")
    @classmethod
    def strip_identifier(cls, value):
        return value.strip()

    @model_validator(mode="after")
    def require_invoice_or_dc(self):
        if not (self.invoice or self.dc):
            raise ValueError("Enter a final Invoice Number or DC Number")
        if self.dc_date is not None and not self.dc:
            raise ValueError("DC Date requires a final DC Number")
        return self


class FileDecision(StrictRequest):
    file_id: UUID
    decision: Literal["Approved", "Rejected", "On Hold"]


class ReviewDrawingFiles(Command):
    revision_id: UUID
    decisions: list[FileDecision] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique_files(self):
        if len({row.file_id for row in self.decisions}) != len(self.decisions):
            raise ValueError("Supply one decision per drawing file")
        return self


class ReturnDrawing(Command):
    revision_id: UUID
