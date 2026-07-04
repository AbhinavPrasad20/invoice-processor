from __future__ import annotations
from decimal import Decimal
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class InvoiceStatus(StrEnum):
    PENDING = "pending"           # Uploaded, awaiting AI extraction
    EXTRACTED = "extracted"       # AI extraction complete, awaiting validation
    VALIDATED = "validated"       # Human reviewed and approved
    REJECTED = "rejected"         # Rejected during review
    EXPORTED = "exported"         # Pushed to D365 or exported as SEPA/CSV
    DUPLICATE = "duplicate"       # Detected as duplicate


class Currency(StrEnum):
    EUR = "EUR"
    USD = "USD"
    GBP = "GBP"


class LineItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price: Decimal
    vat_rate: Decimal = Decimal("0.19")  # German standard VAT
    total_net: Decimal
    total_gross: Decimal


class ExtractedInvoiceData(BaseModel):
    """
    Structured data Claude extracts from a PDF invoice.
    All monetary values are Decimal — never float.
    """
    vendor_name: str
    vendor_address: str | None = None
    vendor_vat_number: str | None = None
    vendor_iban: str | None = None

    invoice_number: str
    invoice_date: date
    due_date: date | None = None

    currency: Currency = Currency.EUR
    net_amount: Decimal
    vat_amount: Decimal
    gross_amount: Decimal

    line_items: list[LineItem] = Field(default_factory=list)
    payment_reference: str | None = None
    notes: str | None = None

    # Confidence score from AI extraction (0.0–1.0)
    extraction_confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))

    @field_validator("gross_amount")
    @classmethod
    def gross_must_equal_net_plus_vat(cls, v: Decimal, info) -> Decimal:
        net = info.data.get("net_amount")
        vat = info.data.get("vat_amount")
        if net is not None and vat is not None:
            expected = net + vat
            # Allow 1 cent tolerance for rounding differences
            if abs(v - expected) > Decimal("0.01"):
                raise ValueError(
                    f"gross_amount {v} != net {net} + vat {vat} = {expected}"
                )
        return v


class InvoiceRecord(BaseModel):
    """Full database record returned from Supabase."""
    id: UUID
    status: InvoiceStatus
    r2_key: str
    original_filename: str
    source: str  # "gmail" | "upload"
    extracted_data: ExtractedInvoiceData | None = None
    rejection_reason: str | None = None
    d365_invoice_id: str | None = None
    created_at: datetime
    updated_at: datetime
    created_by: str | None = None


class InvoiceCreateRequest(BaseModel):
    source: str = "upload"
    original_filename: str


class InvoiceUpdateRequest(BaseModel):
    status: InvoiceStatus | None = None
    extracted_data: ExtractedInvoiceData | None = None
    rejection_reason: str | None = None
