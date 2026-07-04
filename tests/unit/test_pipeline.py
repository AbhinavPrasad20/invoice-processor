"""
Unit tests for the invoice processing pipeline.
Exercises the full flow: PDF → extraction → validation → duplicate check → store.
No external API calls (mock extraction and D365 checks are patched).
"""
import pytest
from unittest.mock import patch
from app import mock_data as store
from app.services.pipeline import process_pdf
from app.services.duplicate_checker import check_store_duplicate


MOCK_PDF = b"%PDF-1.4 mock"
MOCK_PDF_URL = "mock://s3/invoices/2024/01/test.pdf"


@pytest.fixture(autouse=True)
def reset_store():
    store.reset()
    yield
    store.reset()


def _fixed_extraction(vendor="Test GmbH", invoice_nr="TEST-001"):
    return ({
        "vendor_name": vendor,
        "invoice_number": invoice_nr,
        "net_amount": "500.00",
        "vat_amount": "95.00",
        "gross_amount": "595.00",
        "extraction_confidence": "0.90",
        "vendor_iban": "DE89370400440532013000",
        "vendor_vat_number": "DE123456789",
        "invoice_date": "2024-03-01",
        "due_date": "2024-04-01",
        "payment_reference": "TEST-REF",
        "line_items": [],
        "currency": "EUR",
    }, True)


# ── Happy path ────────────────────────────────────────────────────────────────

def test_process_pdf_returns_invoice_id():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "test.pdf", MOCK_PDF_URL, "upload")
    assert inv_id.startswith("inv-")


def test_process_pdf_invoice_appears_in_store():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "test.pdf", MOCK_PDF_URL, "upload")
    assert store.get_by_id(inv_id) is not None


def test_process_pdf_ends_as_extracted():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "test.pdf", MOCK_PDF_URL, "upload")
    assert store.get_by_id(inv_id)["status"] == "extracted"


def test_process_pdf_has_extracted_data():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "invoice.pdf", MOCK_PDF_URL, "upload")
    d = store.get_by_id(inv_id)["extracted_data"]
    assert d is not None
    assert "vendor_name" in d
    assert d["gross_amount"] > 0


def test_process_pdf_stores_pdf_url():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "test.pdf", MOCK_PDF_URL, "upload")
    assert store.get_by_id(inv_id)["pdf_url"] == MOCK_PDF_URL


def test_process_pdf_stores_source_gmail():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        inv_id = process_pdf(MOCK_PDF, "g.pdf", MOCK_PDF_URL, "gmail",
                             gmail_message_id="msg-x", gmail_sender="v@example.com")
    inv = store.get_by_id(inv_id)
    assert inv["source"] == "gmail"
    assert inv["gmail_sender"] == "v@example.com"


def test_process_pdf_error_on_extraction_failure():
    with patch("app.services.pipeline.extract_from_pdf", side_effect=Exception("corrupt PDF")):
        from app.services.pipeline import PipelineError
        with pytest.raises(PipelineError):
            process_pdf(MOCK_PDF, "bad.pdf", MOCK_PDF_URL, "upload")


def test_error_status_saved_on_extraction_failure():
    with patch("app.services.pipeline.extract_from_pdf", side_effect=Exception("corrupt")):
        from app.services.pipeline import PipelineError
        try:
            inv_id = process_pdf(MOCK_PDF, "bad.pdf", MOCK_PDF_URL, "upload")
        except PipelineError:
            pass
    # The error record should be stored (check that at least one error invoice exists)
    errors = [i for i in store.get_all() if i["status"] == "error"]
    assert len(errors) >= 1


# ── Duplicate detection (warnings, not rejections) ────────────────────────────

def test_duplicate_gets_warning_not_rejection():
    """
    Process the same invoice twice.
    Second one should be "extracted" with a duplicate warning — NOT rejected.
    """
    with patch("app.services.pipeline.extract_from_pdf", return_value=_fixed_extraction()):
        with patch("app.services.pipeline.build_duplicate_warnings") as mock_dups:
            # First call: no duplicate
            mock_dups.return_value = []
            id1 = process_pdf(MOCK_PDF, "inv1.pdf", MOCK_PDF_URL, "upload")
            # Second call: duplicate warning returned
            mock_dups.return_value = [{
                "field": "duplicate_d365",
                "message_de": "Duplikat gefunden",
                "message_en": "Duplicate found",
                "severity": "duplicate",
            }]
            id2 = process_pdf(MOCK_PDF, "inv2.pdf", MOCK_PDF_URL, "upload")

    inv2 = store.get_by_id(id2)
    assert inv2["status"] == "extracted"          # NOT rejected
    assert inv2["rejection_reason"] is None       # NOT rejected
    dup_warns = [w for w in inv2["validation_warnings"] if w.get("severity") == "duplicate"]
    assert len(dup_warns) > 0


# ── check_store_duplicate ──────────────────────────────────────────────────────

def test_check_store_duplicate_finds_match():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        with patch("app.services.pipeline.extract_from_pdf", return_value=_fixed_extraction("Acme", "ACME-001")):
            id1 = process_pdf(MOCK_PDF, "acme.pdf", MOCK_PDF_URL, "upload")

    result = check_store_duplicate("Acme", "ACME-001", exclude_id="other")
    assert result == id1


def test_check_store_duplicate_excludes_self():
    with patch("app.services.pipeline.build_duplicate_warnings", return_value=[]):
        with patch("app.services.pipeline.extract_from_pdf", return_value=_fixed_extraction("Self", "SELF-001")):
            id1 = process_pdf(MOCK_PDF, "self.pdf", MOCK_PDF_URL, "upload")

    result = check_store_duplicate("Self", "SELF-001", exclude_id=id1)
    assert result is None


def test_check_store_duplicate_ignores_rejected():
    rejected = store.get_by_id("inv-004")
    assert rejected["status"] == "rejected"
    result = check_store_duplicate(
        rejected["extracted_data"]["vendor_name"],
        rejected["extracted_data"]["invoice_number"],
        exclude_id="unrelated",
    )
    assert result is None
