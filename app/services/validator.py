"""
Invoice validation service.

Validates extracted invoice data before it enters the approval queue.
All warnings/errors are collected (not short-circuited) so reviewers
see the full picture at once.

Works with both Pydantic models (real DB) and plain dicts (mock store).
"""
from __future__ import annotations
import re
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{1,30}$")
_VAT_DE_RE = re.compile(r"^DE\d{9}$")
_MIN_CONFIDENCE = 0.70


@dataclass
class ValidationWarning:
    field: str
    message_de: str
    message_en: str
    severity: str = "warning"   # "warning" | "error"


@dataclass
class ValidationResult:
    is_valid: bool = True
    warnings: list[ValidationWarning] = field(default_factory=list)

    def add_error(self, field: str, message_de: str, message_en: str) -> None:
        self.warnings.append(ValidationWarning(
            field=field, message_de=message_de, message_en=message_en, severity="error"
        ))
        self.is_valid = False

    def add_warning(self, field: str, message_de: str, message_en: str) -> None:
        self.warnings.append(ValidationWarning(
            field=field, message_de=message_de, message_en=message_en, severity="warning"
        ))

    def to_list(self) -> list[dict]:
        """Serialise to list of dicts (for mock store / JSON)."""
        return [
            {
                "field": w.field,
                "message_de": w.message_de,
                "message_en": w.message_en,
                "severity": w.severity,
            }
            for w in self.warnings
        ]


def validate_extracted(data: dict) -> ValidationResult:
    """
    Validate a normalised extracted-data dict.
    Returns ValidationResult with a list of warnings/errors.
    """
    result = ValidationResult()

    vendor_name = data.get("vendor_name", "")
    invoice_number = data.get("invoice_number", "")
    net_amount = data.get("net_amount", 0) or 0
    vat_amount = data.get("vat_amount", 0) or 0
    gross_amount = data.get("gross_amount", 0) or 0
    vendor_vat = data.get("vendor_vat_number")
    vendor_iban = data.get("vendor_iban")
    due_date = data.get("due_date")
    payment_ref = data.get("payment_reference")
    confidence = data.get("extraction_confidence", 0) or 0

    # ── Required fields ───────────────────────────────────────────────────────
    if not vendor_name.strip():
        result.add_error(
            "vendor_name",
            "Lieferantenname fehlt",
            "Vendor name is missing",
        )
    if not invoice_number.strip():
        result.add_error(
            "invoice_number",
            "Rechnungsnummer fehlt",
            "Invoice number is missing",
        )

    # ── Amount sanity ─────────────────────────────────────────────────────────
    if net_amount <= 0:
        result.add_error(
            "net_amount",
            f"Nettobetrag muss positiv sein, erhalten: {net_amount}",
            f"Net amount must be positive, got {net_amount}",
        )
    if gross_amount <= 0:
        result.add_error(
            "gross_amount",
            f"Bruttobetrag muss positiv sein, erhalten: {gross_amount}",
            f"Gross amount must be positive, got {gross_amount}",
        )
    if vat_amount < 0:
        result.add_error(
            "vat_amount",
            f"MwSt. darf nicht negativ sein, erhalten: {vat_amount}",
            f"VAT amount cannot be negative, got {vat_amount}",
        )

    # Gross ≈ Net + VAT (allow 1% rounding tolerance)
    if net_amount > 0 and gross_amount > 0:
        expected = net_amount + vat_amount
        diff = abs(gross_amount - expected)
        if diff > gross_amount * 0.01:
            result.add_warning(
                "gross_amount",
                f"Brutto ({gross_amount:.2f}) ≠ Netto + MwSt. ({expected:.2f})",
                f"Gross ({gross_amount:.2f}) ≠ Net + VAT ({expected:.2f})",
            )

    # ── German VAT number ─────────────────────────────────────────────────────
    if vendor_vat:
        cleaned_vat = vendor_vat.replace(" ", "").upper()
        if not _VAT_DE_RE.match(cleaned_vat):
            result.add_warning(
                "vendor_vat_number",
                f"USt-IdNr. '{vendor_vat}' entspricht nicht dem Format DE+9 Ziffern",
                f"VAT number '{vendor_vat}' does not match German DE+9 digits format",
            )
    else:
        result.add_warning(
            "vendor_vat_number",
            "Keine USt-IdNr. vorhanden",
            "No VAT number found",
        )

    # ── IBAN ──────────────────────────────────────────────────────────────────
    if vendor_iban:
        cleaned_iban = vendor_iban.replace(" ", "").upper()
        if not _IBAN_RE.match(cleaned_iban):
            result.add_error(
                "vendor_iban",
                f"IBAN '{vendor_iban}' hat ungültiges Format",
                f"IBAN '{vendor_iban}' has invalid format",
            )
    else:
        result.add_warning(
            "vendor_iban",
            "Keine IBAN gefunden",
            "No IBAN found",
        )

    # ── Optional but common warnings ─────────────────────────────────────────
    if not due_date:
        result.add_warning(
            "due_date",
            "Kein Fälligkeitsdatum erkannt",
            "No due date detected",
        )
    if not payment_ref:
        result.add_warning(
            "payment_reference",
            "Kein Verwendungszweck gefunden",
            "No payment reference found",
        )

    # ── AI confidence ─────────────────────────────────────────────────────────
    if confidence < _MIN_CONFIDENCE:
        result.add_warning(
            "extraction_confidence",
            f"Niedrige KI-Konfidenz ({confidence:.0%}) — bitte alle Felder prüfen",
            f"Low AI confidence ({confidence:.0%}) — please review all fields",
        )

    logger.info(
        "Validation: valid=%s errors=%d warnings=%d",
        result.is_valid,
        sum(1 for w in result.warnings if w.severity == "error"),
        sum(1 for w in result.warnings if w.severity == "warning"),
    )
    return result
