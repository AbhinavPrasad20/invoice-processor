"""
Unit tests for the invoice validation service.
Uses dummy extracted-data dicts — no API calls.
"""
import pytest
from app.services.validator import validate_extracted


# ── Fixtures ──────────────────────────────────────────────────────────────────

VALID_INVOICE = {
    "vendor_name": "TechSupply GmbH",
    "vendor_vat_number": "DE123456789",
    "vendor_iban": "DE89370400440532013000",
    "invoice_number": "TS-2024-0042",
    "invoice_date": "2024-01-15",
    "due_date": "2024-02-14",
    "currency": "EUR",
    "net_amount": 4200.00,
    "vat_amount": 798.00,
    "gross_amount": 4998.00,
    "payment_reference": "REF-TS-0042",
    "extraction_confidence": 0.97,
    "line_items": [],
}


# ── Happy path ────────────────────────────────────────────────────────────────

def test_valid_invoice_passes():
    result = validate_extracted(VALID_INVOICE)
    assert result.is_valid
    errors = [w for w in result.warnings if w.severity == "error"]
    assert not errors, f"Unexpected errors: {errors}"


def test_valid_invoice_has_no_critical_warnings():
    result = validate_extracted(VALID_INVOICE)
    # No errors — only informational warnings are acceptable
    for w in result.warnings:
        assert w.severity != "error", f"Unexpected error: {w.message_en}"


# ── Required fields ───────────────────────────────────────────────────────────

def test_missing_vendor_name_is_error():
    data = {**VALID_INVOICE, "vendor_name": ""}
    result = validate_extracted(data)
    assert not result.is_valid
    assert any("vendor_name" in w.field for w in result.warnings if w.severity == "error")


def test_missing_invoice_number_is_error():
    data = {**VALID_INVOICE, "invoice_number": ""}
    result = validate_extracted(data)
    assert not result.is_valid
    assert any("invoice_number" in w.field for w in result.warnings)


# ── Amount checks ─────────────────────────────────────────────────────────────

def test_zero_net_amount_is_error():
    data = {**VALID_INVOICE, "net_amount": 0}
    result = validate_extracted(data)
    assert not result.is_valid


def test_negative_gross_is_error():
    data = {**VALID_INVOICE, "gross_amount": -100.00}
    result = validate_extracted(data)
    assert not result.is_valid


def test_gross_mismatch_triggers_warning():
    # Gross should be net + vat; big discrepancy → warning
    data = {**VALID_INVOICE, "gross_amount": 9999.00}
    result = validate_extracted(data)
    warning_fields = [w.field for w in result.warnings]
    assert "gross_amount" in warning_fields


# ── IBAN validation ───────────────────────────────────────────────────────────

def test_invalid_iban_format_is_error():
    data = {**VALID_INVOICE, "vendor_iban": "NOTANIBAN12345"}
    result = validate_extracted(data)
    assert not result.is_valid
    assert any("iban" in w.field.lower() for w in result.warnings if w.severity == "error")


def test_iban_with_spaces_is_valid():
    # IBANs often have spaces — validator should strip them
    data = {**VALID_INVOICE, "vendor_iban": "DE89 3704 0044 0532 0130 00"}
    result = validate_extracted(data)
    iban_errors = [w for w in result.warnings if "iban" in w.field.lower() and w.severity == "error"]
    assert not iban_errors


def test_missing_iban_is_warning_not_error():
    data = {**VALID_INVOICE, "vendor_iban": None}
    result = validate_extracted(data)
    # Missing IBAN = warning, not hard error (some vendors accept non-SEPA)
    iban_warnings = [w for w in result.warnings if "iban" in w.field.lower()]
    assert iban_warnings
    assert all(w.severity == "warning" for w in iban_warnings)


# ── VAT number ────────────────────────────────────────────────────────────────

def test_invalid_german_vat_number_triggers_warning():
    data = {**VALID_INVOICE, "vendor_vat_number": "GB123456789"}  # UK format
    result = validate_extracted(data)
    assert any("vat" in w.field.lower() for w in result.warnings)


def test_valid_german_vat_number_passes():
    data = {**VALID_INVOICE, "vendor_vat_number": "DE987654321"}
    result = validate_extracted(data)
    vat_errors = [w for w in result.warnings if "vat" in w.field.lower() and w.severity == "error"]
    assert not vat_errors


def test_missing_vat_number_is_warning():
    data = {**VALID_INVOICE, "vendor_vat_number": None}
    result = validate_extracted(data)
    vat_warn = [w for w in result.warnings if "vat" in w.field.lower()]
    assert vat_warn


# ── Confidence threshold ──────────────────────────────────────────────────────

def test_low_confidence_triggers_warning():
    data = {**VALID_INVOICE, "extraction_confidence": 0.50}
    result = validate_extracted(data)
    conf_warnings = [w for w in result.warnings if "confidence" in w.field]
    assert conf_warnings


def test_high_confidence_no_warning():
    data = {**VALID_INVOICE, "extraction_confidence": 0.95}
    result = validate_extracted(data)
    conf_warnings = [w for w in result.warnings if "confidence" in w.field]
    assert not conf_warnings


# ── Serialisation ─────────────────────────────────────────────────────────────

def test_to_list_returns_serialisable_dicts():
    result = validate_extracted(VALID_INVOICE)
    lst = result.to_list()
    assert isinstance(lst, list)
    for item in lst:
        assert "field" in item
        assert "message_de" in item
        assert "message_en" in item
        assert "severity" in item


def test_warnings_have_both_languages():
    data = {**VALID_INVOICE, "vendor_iban": None, "vendor_vat_number": None}
    result = validate_extracted(data)
    for w in result.to_list():
        assert w["message_de"], f"Missing German message for {w['field']}"
        assert w["message_en"], f"Missing English message for {w['field']}"
