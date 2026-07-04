"""
In-memory mock store.
Simulates workflow state for UI testing — no real database needed.
State persists for the lifetime of the server process; resets on restart.

Statuses:
  extracted  → pipeline ran OK, awaiting human review
  validated  → approved by a human
  rejected   → rejected by a human
  exported   → included in a SEPA/Bank CSV export
  error      → pipeline failed (Claude timeout, corrupt PDF, etc.)
"""
from __future__ import annotations
import copy
from datetime import datetime
from typing import Any

# ── Seed data ─────────────────────────────────────────────────────────────────

_SEED: list[dict[str, Any]] = [
    {
        "id": "inv-001",
        "status": "validated",
        "original_filename": "Rechnung_TechSupply_Jan2024.pdf",
        "pdf_url": "mock://s3/invoices/2024/01/abc123_Rechnung_TechSupply_Jan2024.pdf",
        "source": "upload",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "TechSupply GmbH",
            "vendor_address": "Berliner Str. 42, 10115 Berlin",
            "vendor_vat_number": "DE123456789",
            "vendor_iban": "DE89 3704 0044 0532 0130 00",
            "invoice_number": "TS-2024-0042",
            "invoice_date": "2024-01-15",
            "due_date": "2024-02-14",
            "currency": "EUR",
            "net_amount": 4200.00,
            "vat_amount": 798.00,
            "gross_amount": 4998.00,
            "line_items": [
                {"description": "Laptop Dell XPS 15", "quantity": 2, "unit_price": 1500.00, "vat_rate": 0.19, "total_net": 3000.00, "total_gross": 3570.00},
                {"description": "Wireless Maus Logitech MX", "quantity": 4, "unit_price": 75.00, "vat_rate": 0.19, "total_net": 300.00, "total_gross": 357.00},
                {"description": "USB-C Hub 7-Port", "quantity": 4, "unit_price": 90.00, "vat_rate": 0.19, "total_net": 360.00, "total_gross": 428.40},
            ],
            "payment_reference": "REF-TS-0042",
            "extraction_confidence": 0.97,
        },
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-01-16T09:12:00",
        "updated_at": "2024-01-17T14:30:00",
        "approved_by": "Max Müller",
        "approved_at": "2024-01-17T14:30:00",
    },
    {
        "id": "inv-002",
        "status": "extracted",
        "original_filename": "invoice_cloudhost_feb.pdf",
        "pdf_url": "mock://s3/invoices/2024/02/bcd234_invoice_cloudhost_feb.pdf",
        "source": "gmail",
        "gmail_sender": "billing@cloudhost.ag",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "CloudHost AG",
            "vendor_address": "Am Technologiepark 5, 80807 München",
            "vendor_vat_number": "DE987654321",
            "vendor_iban": "DE21 7002 0270 0012 3456 78",
            "invoice_number": "CH-2024-0128",
            "invoice_date": "2024-02-01",
            "due_date": "2024-03-01",
            "currency": "EUR",
            "net_amount": 890.00,
            "vat_amount": 169.10,
            "gross_amount": 1059.10,
            "line_items": [
                {"description": "Cloud Hosting Premium (Feb 2024)", "quantity": 1, "unit_price": 690.00, "vat_rate": 0.19, "total_net": 690.00, "total_gross": 821.10},
                {"description": "Backup Storage 500GB", "quantity": 1, "unit_price": 200.00, "vat_rate": 0.19, "total_net": 200.00, "total_gross": 238.00},
            ],
            "payment_reference": None,
            "extraction_confidence": 0.91,
        },
        "validation_warnings": [
            {"field": "payment_reference", "message_de": "Kein Verwendungszweck gefunden", "message_en": "No payment reference found", "severity": "warning"},
        ],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-02-02T08:44:00",
        "updated_at": "2024-02-02T08:44:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-003",
        "status": "error",
        "original_filename": "Lieferantenrechnung_März.pdf",
        "pdf_url": "mock://s3/invoices/2024/03/cde345_Lieferantenrechnung_März.pdf",
        "source": "upload",
        "pipeline_notes": ["Extraction failed: PDF appears to be scanned image with insufficient resolution. Claude returned no parseable JSON."],
        "extracted_data": None,
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-03-05T11:20:00",
        "updated_at": "2024-03-05T11:21:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-004",
        "status": "rejected",
        "original_filename": "rchng_buero_2024.pdf",
        "pdf_url": "mock://s3/invoices/2024/03/def456_rchng_buero_2024.pdf",
        "source": "gmail",
        "gmail_sender": "rechnungen@buero-schneider.de",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "Bürobedarf Schneider",
            "vendor_address": "Hauptstr. 12, 60313 Frankfurt",
            "vendor_vat_number": None,
            "vendor_iban": "DE50 2000 0000 2020 0123 45",
            "invoice_number": "BS-2024-217",
            "invoice_date": "2024-03-10",
            "due_date": "2024-03-24",
            "currency": "EUR",
            "net_amount": 145.80,
            "vat_amount": 27.70,
            "gross_amount": 173.50,
            "line_items": [
                {"description": "Druckerpapier A4 (5x Karton)", "quantity": 5, "unit_price": 18.90, "vat_rate": 0.19, "total_net": 94.50, "total_gross": 112.46},
                {"description": "Kugelschreiber Set", "quantity": 3, "unit_price": 12.50, "vat_rate": 0.19, "total_net": 37.50, "total_gross": 44.63},
            ],
            "payment_reference": "BS-217",
            "extraction_confidence": 0.88,
        },
        "validation_warnings": [
            {"field": "vendor_vat_number", "message_de": "Keine USt-IdNr. vorhanden", "message_en": "No VAT number found", "severity": "warning"},
        ],
        "rejection_reason": "Doppelte Rechnung — bereits als BS-2024-215 verarbeitet",
        "d365_invoice_id": None,
        "created_at": "2024-03-11T10:05:00",
        "updated_at": "2024-03-11T15:22:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-005",
        "status": "exported",
        "original_filename": "Wartungsvertrag_Q1.pdf",
        "pdf_url": "mock://s3/invoices/2024/02/efg567_Wartungsvertrag_Q1.pdf",
        "source": "upload",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "Service & Wartung AG",
            "vendor_address": "Industrieweg 77, 40210 Düsseldorf",
            "vendor_vat_number": "DE456789123",
            "vendor_iban": "DE27 2004 1155 0534 3200 00",
            "invoice_number": "SW-2024-Q1-001",
            "invoice_date": "2024-01-31",
            "due_date": "2024-02-28",
            "currency": "EUR",
            "net_amount": 12500.00,
            "vat_amount": 2375.00,
            "gross_amount": 14875.00,
            "line_items": [
                {"description": "Wartungsvertrag Q1 2024 — Maschinenpark", "quantity": 1, "unit_price": 12500.00, "vat_rate": 0.19, "total_net": 12500.00, "total_gross": 14875.00},
            ],
            "payment_reference": "WART-Q1-2024",
            "extraction_confidence": 0.99,
        },
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": "D365-INV-44821",
        "created_at": "2024-02-01T08:00:00",
        "updated_at": "2024-02-15T09:00:00",
        "approved_by": "Anna Schmidt",
        "approved_at": "2024-02-05T10:15:00",
    },
    {
        "id": "inv-006",
        "status": "extracted",
        "original_filename": "Marketing_Agentur_Feb2024.pdf",
        "pdf_url": "mock://s3/invoices/2024/02/fgh678_Marketing_Agentur_Feb2024.pdf",
        "source": "gmail",
        "gmail_sender": "billing@kreativstudio.de",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "Kreativ Studio Berlin GmbH",
            "vendor_address": "Kastanienallee 33, 10119 Berlin",
            "vendor_vat_number": "DE112233445",
            "vendor_iban": "DE02 1001 0010 0283 2109 07",
            "invoice_number": "KSB-2024-089",
            "invoice_date": "2024-02-20",
            "due_date": "2024-03-21",
            "currency": "EUR",
            "net_amount": 3200.00,
            "vat_amount": 608.00,
            "gross_amount": 3808.00,
            "line_items": [
                {"description": "Corporate Design Überarbeitung", "quantity": 1, "unit_price": 2000.00, "vat_rate": 0.19, "total_net": 2000.00, "total_gross": 2380.00},
                {"description": "Social Media Kampagne Feb", "quantity": 1, "unit_price": 1200.00, "vat_rate": 0.19, "total_net": 1200.00, "total_gross": 1428.00},
            ],
            "payment_reference": "KSB-089-2024",
            "extraction_confidence": 0.94,
        },
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-02-21T13:30:00",
        "updated_at": "2024-02-21T13:30:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-007",
        "status": "extracted",
        "original_filename": "Rechnung_Schneider_Monat2.pdf",
        "pdf_url": "mock://s3/invoices/2024/03/ghi789_Rechnung_Schneider_Monat2.pdf",
        "source": "gmail",
        "gmail_sender": "rechnungen@buero-schneider.de",
        "pipeline_notes": [],
        "extracted_data": {
        "vendor_name": "Bürobedarf Schneider",
        "vendor_address": "Hauptstr. 12, 60313 Frankfurt",
        "vendor_vat_number": None,
        "vendor_iban": "DE50 2000 0000 2020 0123 45",
        "invoice_number": "BS-2024-218",
        "invoice_date": "2024-04-10",
        "due_date": None,
        "currency": "EUR",
        "net_amount": 145.80,
        "vat_amount": 27.70,
        "gross_amount": 173.50,
        "line_items": [],
        "payment_reference": "BS-218",
        "extraction_confidence": 0.87,
    },
    "validation_warnings": [
        {
            "field": "duplicate_d365",
            "message_de": "Mögliches Duplikat — Rechnung 'BS-2024-218' existiert bereits in D365FO (ID: D365-INV-22301, Status: Posted)",
            "message_en": "Possible duplicate — invoice 'BS-2024-218' already exists in D365FO (ID: D365-INV-22301, status: Posted)",
                "severity": "duplicate",
            },
            {
                "field": "due_date",
                "message_de": "Kein Fälligkeitsdatum erkannt",
                "message_en": "No due date detected",
                "severity": "warning",
            },
        ],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-03-12T09:00:00",
        "updated_at": "2024-03-12T09:01:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-008",
        "status": "validated",
        "original_filename": "Steuerberatung_Q4_2023.pdf",
        "pdf_url": "mock://s3/invoices/2024/01/hij890_Steuerberatung_Q4_2023.pdf",
        "source": "upload",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "Wirtschaftsprüfung König & Partner",
            "vendor_address": "Kronprinzenstr. 15, 44135 Dortmund",
            "vendor_vat_number": "DE334455667",
            "vendor_iban": "DE23 4401 0046 0420 1543 00",
            "invoice_number": "WKP-2024-001",
            "invoice_date": "2024-01-10",
            "due_date": "2024-02-09",
            "currency": "EUR",
            "net_amount": 7800.00,
            "vat_amount": 1482.00,
            "gross_amount": 9282.00,
            "line_items": [
                {"description": "Steuerberatung Q4 2023 (40h à 195 €)", "quantity": 40, "unit_price": 195.00, "vat_rate": 0.19, "total_net": 7800.00, "total_gross": 9282.00},
            ],
            "payment_reference": "WKP-Q4-2023",
            "extraction_confidence": 0.98,
        },
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-01-11T10:00:00",
        "updated_at": "2024-01-18T16:00:00",
        "approved_by": "Max Müller",
        "approved_at": "2024-01-18T16:00:00",
    },
    {
        "id": "inv-009",
        "status": "extracted",
        "original_filename": "IT_Dienstleistung_März2024.pdf",
        "pdf_url": "mock://s3/invoices/2024/03/ijk901_IT_Dienstleistung_März2024.pdf",
        "source": "upload",
        "pipeline_notes": ["⚠ Mock extraction — set ANTHROPIC_API_KEY for real extraction"],
        "extracted_data": {
            "vendor_name": "Digital Solutions GmbH",
            "vendor_address": "Unter den Linden 17, 10117 Berlin",
            "vendor_vat_number": "DE445566778",
            "vendor_iban": "DE86 2004 1155 0534 1000 02",
            "invoice_number": "DS-2024-0055",
            "invoice_date": "2024-03-14",
            "due_date": "2024-04-13",
            "currency": "EUR",
            "net_amount": 5900.00,
            "vat_amount": 1121.00,
            "gross_amount": 7021.00,
            "line_items": [
                {"description": "IT-Beratung März 2024", "quantity": 20, "unit_price": 195.00, "vat_rate": 0.19, "total_net": 3900.00, "total_gross": 4641.00},
                {"description": "Server-Konfiguration", "quantity": 1, "unit_price": 2000.00, "vat_rate": 0.19, "total_net": 2000.00, "total_gross": 2380.00},
            ],
            "payment_reference": "DS-55-2024",
            "extraction_confidence": 0.95,
        },
        "validation_warnings": [],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-03-15T16:40:00",
        "updated_at": "2024-03-15T16:40:00",
        "approved_by": None,
        "approved_at": None,
    },
    {
        "id": "inv-010",
        "status": "extracted",
        "original_filename": "Fuhrpark_Tankkarte_Feb.pdf",
        "pdf_url": "mock://s3/invoices/2024/03/jkl012_Fuhrpark_Tankkarte_Feb.pdf",
        "source": "gmail",
        "gmail_sender": "invoices@aral-fleet.de",
        "pipeline_notes": [],
        "extracted_data": {
            "vendor_name": "Aral Tankstellen AG",
            "vendor_address": "Wittener Str. 45, 44789 Bochum",
            "vendor_vat_number": "DE556677889",
            "vendor_iban": None,
            "invoice_number": "ARAL-2024-0067",
            "invoice_date": "2024-02-29",
            "due_date": None,
            "currency": "EUR",
            "net_amount": 2340.56,
            "vat_amount": 333.56,
            "gross_amount": 2674.12,
            "line_items": [
                {"description": "Kraftstoff Tankkarte Feb 2024", "quantity": 1, "unit_price": 2340.56, "vat_rate": 0.143, "total_net": 2340.56, "total_gross": 2674.12},
            ],
            "payment_reference": "ARAL-FEB-24",
            "extraction_confidence": 0.72,
        },
        "validation_warnings": [
            {"field": "extraction_confidence", "message_de": "Niedrige KI-Konfidenz (72%) — bitte alle Felder prüfen", "message_en": "Low AI confidence (72%) — please review all fields", "severity": "warning"},
            {"field": "vendor_iban", "message_de": "Keine IBAN gefunden", "message_en": "No IBAN found", "severity": "warning"},
            {"field": "due_date", "message_de": "Kein Fälligkeitsdatum erkannt", "message_en": "No due date detected", "severity": "warning"},
        ],
        "rejection_reason": None,
        "d365_invoice_id": None,
        "created_at": "2024-03-01T07:30:00",
        "updated_at": "2024-03-01T07:30:00",
        "approved_by": None,
        "approved_at": None,
    },
]

# ── Mock users ─────────────────────────────────────────────────────────────────

MOCK_USERS = {
    "admin":    {"id": "u1", "email": "anna.schmidt@firma.de",  "full_name": "Anna Schmidt",  "role": "admin"},
    "approver": {"id": "u2", "email": "max.mueller@firma.de",   "full_name": "Max Müller",    "role": "approver"},
    "viewer":   {"id": "u3", "email": "lisa.weber@firma.de",    "full_name": "Lisa Weber",    "role": "viewer"},
}

# ── In-memory store ────────────────────────────────────────────────────────────

_store: list[dict[str, Any]] = copy.deepcopy(_SEED)


def get_all(status: str | None = None, search: str | None = None) -> list[dict]:
    result = list(_store)
    if status and status != "all":
        result = [i for i in result if i["status"] == status]
    if search:
        q = search.lower()
        result = [
            i for i in result
            if q in (i.get("extracted_data") or {}).get("vendor_name", "").lower()
            or q in (i.get("extracted_data") or {}).get("invoice_number", "").lower()
            or q in i["original_filename"].lower()
        ]
    return sorted(result, key=lambda x: x["created_at"], reverse=True)


def get_by_id(invoice_id: str) -> dict | None:
    return next((i for i in _store if i["id"] == invoice_id), None)


def approve(invoice_id: str, approver_name: str) -> bool:
    inv = get_by_id(invoice_id)
    if not inv or inv["status"] != "extracted":
        return False
    inv["status"] = "validated"
    inv["approved_by"] = approver_name
    inv["approved_at"] = datetime.now().isoformat()
    inv["updated_at"] = datetime.now().isoformat()
    return True


def reject(invoice_id: str, reason: str) -> bool:
    inv = get_by_id(invoice_id)
    if not inv:
        return False
    inv["status"] = "rejected"
    inv["rejection_reason"] = reason
    inv["updated_at"] = datetime.now().isoformat()
    return True


def mark_exported(invoice_ids: list[str]) -> int:
    count = 0
    for inv in _store:
        if inv["id"] in invoice_ids and inv["status"] == "validated":
            inv["status"] = "exported"
            inv["updated_at"] = datetime.now().isoformat()
            count += 1
    return count


def add_invoice(inv: dict) -> None:
    _store.insert(0, inv)


def update_invoice(invoice_id: str, updates: dict) -> bool:
    inv = get_by_id(invoice_id)
    if not inv:
        return False
    inv.update(updates)
    inv["updated_at"] = datetime.now().isoformat()
    return True


def get_stats() -> dict[str, int]:
    counts: dict[str, int] = {
        "extracted": 0, "validated": 0, "rejected": 0, "exported": 0, "error": 0,
    }
    for i in _store:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    return counts


def get_validated_value() -> float:
    return sum(
        i["extracted_data"]["gross_amount"]
        for i in _store
        if i["status"] == "validated" and i.get("extracted_data")
    )


def reset() -> None:
    """Reset store to seed data (useful for testing)."""
    global _store
    _store = copy.deepcopy(_SEED)
