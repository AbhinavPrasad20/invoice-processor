"""
Unit tests for D365FO CSV export service.
Uses dummy invoice dicts — no external calls.
"""
import csv
import io
import pytest
from app.services.d365_exporter import (
    export_d365fo_headers,
    export_d365fo_lines,
    export_d365fo_bundle,
    _format_date,
    _derive_vendor_account,
)


# ── Test data ─────────────────────────────────────────────────────────────────

INVOICE_A = {
    "id": "inv-test-001",
    "status": "validated",
    "original_filename": "rechnung_techsupply.pdf",
    "extracted_data": {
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
        "line_items": [
            {
                "description": "Laptop Dell XPS 15",
                "quantity": 2.0,
                "unit_price": 1500.00,
                "vat_rate": 0.19,
                "total_net": 3000.00,
                "total_gross": 3570.00,
            },
            {
                "description": "USB-C Hub",
                "quantity": 4.0,
                "unit_price": 90.00,
                "vat_rate": 0.19,
                "total_net": 360.00,
                "total_gross": 428.40,
            },
        ],
    },
}

INVOICE_B = {
    "id": "inv-test-002",
    "status": "validated",
    "original_filename": "cloudhost_feb.pdf",
    "extracted_data": {
        "vendor_name": "CloudHost AG",
        "vendor_vat_number": "DE987654321",
        "vendor_iban": "DE21700202700012345678",
        "invoice_number": "CH-2024-0128",
        "invoice_date": "2024-02-01",
        "due_date": "2024-03-01",
        "currency": "EUR",
        "net_amount": 890.00,
        "vat_amount": 169.10,
        "gross_amount": 1059.10,
        "payment_reference": None,
        "line_items": [],   # No line items — should produce summary row
    },
}


# ── Date formatter ────────────────────────────────────────────────────────────

def test_format_date_iso_to_us():
    assert _format_date("2024-01-15") == "01/15/2024"


def test_format_date_none_returns_empty():
    assert _format_date(None) == ""


def test_format_date_invalid_returns_original():
    assert _format_date("not-a-date") == "not-a-date"


# ── Vendor account derivation ─────────────────────────────────────────────────

def test_derive_vendor_account_uses_alphanumeric():
    code = _derive_vendor_account("TechSupply GmbH", None)
    assert code == "TECHSU"


def test_derive_vendor_account_fallback_for_empty():
    code = _derive_vendor_account("", None)
    assert code == "V00001"


# ── Headers CSV ───────────────────────────────────────────────────────────────

def _parse_csv(content: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content))
    return list(reader)


def test_headers_csv_has_correct_columns():
    csv_str = export_d365fo_headers([INVOICE_A])
    rows = _parse_csv(csv_str)
    assert len(rows) == 1
    row = rows[0]
    assert "HEADERREFERENCE" in row
    assert "VENDORACCOUNT" in row
    assert "INVOICENUMBER" in row
    assert "INVOICECURRENCY" in row
    assert "VENDORINVOICETOTALAMOUNT" in row
    assert "VENDORINVOICETOTALTAXAMOUNT" in row
    assert "DOCUMENTDATE" in row
    assert "DUEDATE" in row


def test_headers_csv_values():
    csv_str = export_d365fo_headers([INVOICE_A])
    rows = _parse_csv(csv_str)
    row = rows[0]
    assert row["HEADERREFERENCE"] == "inv-test-001"
    assert row["INVOICENUMBER"] == "TS-2024-0042"
    assert row["INVOICECURRENCY"] == "EUR"
    assert row["VENDORINVOICETOTALAMOUNT"] == "4998.00"
    assert row["VENDORINVOICETOTALTAXAMOUNT"] == "798.00"
    assert row["DOCUMENTDATE"] == "01/15/2024"
    assert row["DUEDATE"] == "02/14/2024"
    assert row["VENDORIBAN"] == "DE89370400440532013000"
    assert row["VENDORVATID"] == "DE123456789"


def test_headers_csv_multiple_invoices():
    csv_str = export_d365fo_headers([INVOICE_A, INVOICE_B])
    rows = _parse_csv(csv_str)
    assert len(rows) == 2
    ids = {r["HEADERREFERENCE"] for r in rows}
    assert ids == {"inv-test-001", "inv-test-002"}


def test_headers_csv_missing_due_date():
    inv = {**INVOICE_B, "extracted_data": {**INVOICE_B["extracted_data"], "due_date": None}}
    csv_str = export_d365fo_headers([inv])
    rows = _parse_csv(csv_str)
    assert rows[0]["DUEDATE"] == ""


# ── Lines CSV ─────────────────────────────────────────────────────────────────

def test_lines_csv_has_correct_columns():
    csv_str = export_d365fo_lines([INVOICE_A])
    rows = _parse_csv(csv_str)
    assert len(rows) == 2  # 2 line items
    assert "HEADERREFERENCE" in rows[0]
    assert "LINENUM" in rows[0]
    assert "ITEMDESCRIPTION" in rows[0]
    assert "QUANTITY" in rows[0]
    assert "UNITPRICE" in rows[0]
    assert "LINEAMOUNT" in rows[0]
    assert "SALESTAXGROUP" in rows[0]


def test_lines_csv_line_numbers():
    csv_str = export_d365fo_lines([INVOICE_A])
    rows = _parse_csv(csv_str)
    assert rows[0]["LINENUM"] == "1"
    assert rows[1]["LINENUM"] == "2"


def test_lines_csv_values():
    csv_str = export_d365fo_lines([INVOICE_A])
    rows = _parse_csv(csv_str)
    row1 = rows[0]
    assert row1["ITEMDESCRIPTION"] == "Laptop Dell XPS 15"
    assert row1["QUANTITY"] == "2.00"
    assert row1["UNITPRICE"] == "1500.00"
    assert row1["LINEAMOUNT"] == "3000.00"
    assert row1["VATRATE"] == "19"


def test_lines_csv_no_line_items_creates_summary_row():
    csv_str = export_d365fo_lines([INVOICE_B])
    rows = _parse_csv(csv_str)
    assert len(rows) == 1
    assert rows[0]["LINENUM"] == "1"
    assert "CH-2024-0128" in rows[0]["ITEMDESCRIPTION"]


def test_lines_csv_multiple_invoices():
    csv_str = export_d365fo_lines([INVOICE_A, INVOICE_B])
    rows = _parse_csv(csv_str)
    # INVOICE_A: 2 lines, INVOICE_B: 1 summary line = 3 total
    assert len(rows) == 3
    refs = [r["HEADERREFERENCE"] for r in rows]
    assert refs.count("inv-test-001") == 2
    assert refs.count("inv-test-002") == 1


# ── Bundle ────────────────────────────────────────────────────────────────────

def test_bundle_returns_two_files():
    bundle = export_d365fo_bundle([INVOICE_A, INVOICE_B])
    assert len(bundle) == 2
    filenames = list(bundle.keys())
    assert any("headers" in f for f in filenames)
    assert any("lines" in f for f in filenames)


def test_bundle_files_are_bytes():
    bundle = export_d365fo_bundle([INVOICE_A])
    for content in bundle.values():
        assert isinstance(content, bytes)


def test_bundle_csv_is_parseable():
    bundle = export_d365fo_bundle([INVOICE_A])
    for content in bundle.values():
        csv_str = content.decode("utf-8")
        rows = _parse_csv(csv_str)
        assert len(rows) >= 1
