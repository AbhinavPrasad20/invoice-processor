"""
Unit tests for the AI extraction service.
No actual Claude API calls — tests use mock fallback and normaliser.
"""
import pytest
from app.services.ai_extractor import normalise_extracted, _mock_extract, extract_from_pdf


# ── Normaliser ────────────────────────────────────────────────────────────────

def test_normalise_converts_decimal_strings_to_floats():
    raw = {
        "vendor_name": "Acme GmbH",
        "vendor_address": None,
        "vendor_vat_number": None,
        "vendor_iban": None,
        "invoice_number": "ACM-001",
        "invoice_date": "2024-01-15",
        "due_date": None,
        "currency": "EUR",
        "net_amount": "1000.00",
        "vat_amount": "190.00",
        "gross_amount": "1190.00",
        "line_items": [],
        "payment_reference": None,
        "notes": None,
        "extraction_confidence": "0.95",
    }
    result = normalise_extracted(raw)
    assert result["net_amount"] == pytest.approx(1000.00)
    assert result["vat_amount"] == pytest.approx(190.00)
    assert result["gross_amount"] == pytest.approx(1190.00)
    assert result["extraction_confidence"] == pytest.approx(0.95)


def test_normalise_handles_missing_fields_gracefully():
    raw = {
        "vendor_name": "Minimal GmbH",
        "invoice_number": "MIN-001",
        "net_amount": "500.00",
        "vat_amount": "95.00",
        "gross_amount": "595.00",
        "extraction_confidence": "0.80",
        # all other fields absent
    }
    result = normalise_extracted(raw)
    assert result["vendor_name"] == "Minimal GmbH"
    assert result["vendor_iban"] is None
    assert result["line_items"] == []


def test_normalise_line_items():
    raw = {
        "vendor_name": "Test",
        "invoice_number": "T-001",
        "net_amount": "100.00",
        "vat_amount": "19.00",
        "gross_amount": "119.00",
        "extraction_confidence": "0.9",
        "line_items": [
            {
                "description": "Widget A",
                "quantity": "2",
                "unit_price": "50.00",
                "vat_rate": "0.19",
                "total_net": "100.00",
                "total_gross": "119.00",
            }
        ],
    }
    result = normalise_extracted(raw)
    assert len(result["line_items"]) == 1
    li = result["line_items"][0]
    assert li["description"] == "Widget A"
    assert li["quantity"] == pytest.approx(2.0)
    assert li["unit_price"] == pytest.approx(50.0)
    assert li["vat_rate"] == pytest.approx(0.19)


def test_normalise_handles_float_amounts_in_raw():
    # Some older code paths may pass floats
    raw = {
        "vendor_name": "Float Co",
        "invoice_number": "F-001",
        "net_amount": 250.5,
        "vat_amount": 47.6,
        "gross_amount": 298.1,
        "extraction_confidence": 0.88,
        "line_items": [],
    }
    result = normalise_extracted(raw)
    assert result["net_amount"] == pytest.approx(250.5)


def test_normalise_unknown_vendor_defaults():
    raw = {
        "vendor_name": None,
        "invoice_number": "X-001",
        "net_amount": "10.00",
        "vat_amount": "1.90",
        "gross_amount": "11.90",
        "extraction_confidence": "0.60",
        "line_items": [],
    }
    result = normalise_extracted(raw)
    assert result["vendor_name"] == "Unknown"


# ── Mock extraction ───────────────────────────────────────────────────────────

def test_mock_extract_returns_dict():
    result = _mock_extract()
    assert isinstance(result, dict)
    assert "vendor_name" in result
    assert "invoice_number" in result
    assert "gross_amount" in result


def test_mock_extract_has_unique_invoice_numbers():
    import time
    r1 = _mock_extract()
    time.sleep(0.01)
    r2 = _mock_extract()
    # Invoice numbers should differ (timestamp-based)
    assert r1["invoice_number"] != r2["invoice_number"]


def test_extract_from_pdf_uses_mock_without_api_key(monkeypatch):
    """Without an API key, extract_from_pdf must return mock data and is_mock=True."""
    from app import config as cfg
    # Ensure no API key is present
    monkeypatch.setattr(cfg.get_settings(), "anthropic_api_key", None, raising=False)
    # Re-patch has_anthropic property
    monkeypatch.setattr(
        "app.services.ai_extractor.get_settings",
        lambda: type("S", (), {"has_anthropic": False})()
    )
    raw, is_mock = extract_from_pdf(b"%PDF-1.4 test")
    assert is_mock is True
    assert isinstance(raw, dict)
    assert "vendor_name" in raw
