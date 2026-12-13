from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field


class AuditStatus(StrEnum):
    VERIFIED = "VERIFIED"
    QUARANTINED = "QUARANTINED"


class LineItem(BaseModel):
    sku: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    quantity: Decimal = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0)
    line_total: Decimal = Field(..., ge=0)


class ExtractedInvoice(BaseModel):
    invoice_id: str = Field(..., min_length=1)
    vendor_name: str = Field(..., min_length=1)
    invoice_date: date
    currency: str = Field(default="USD", min_length=3, max_length=3)
    line_items: list[LineItem] = Field(..., min_length=1)
    reported_subtotal: Decimal = Field(..., ge=0)
    reported_tax: Decimal = Field(..., ge=0)
    reported_grand_total: Decimal = Field(..., ge=0)
    source_file: str = ""


class DiscrepancyRecord(BaseModel):
    invoice_id: str
    vendor_name: str
    rule_violated: str
    expected_value: Decimal
    reported_value: Decimal
    variance: Decimal
    source_file: str


class AuditBatchResult(BaseModel):
    invoices: list[ExtractedInvoice]
    discrepancies: list[DiscrepancyRecord]
    verified_invoice_ids: set[str]
    quarantined_invoice_ids: set[str]
