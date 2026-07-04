"""
AI extraction service using Anthropic Claude.

Design principle: Claude is called ONCE per invoice with a structured
prompt that returns JSON. We never call Claude in a loop or retry
with a new prompt — every failure is logged and surfaced for human review.
This keeps API costs predictable.

When ANTHROPIC_API_KEY is not configured, extract_from_pdf() returns
a deterministic mock result so the rest of the pipeline still works in dev.
"""
from __future__ import annotations
import base64
import json
import logging
from decimal import Decimal, InvalidOperation
from app.config import get_settings

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT = """
You are an invoice data extraction specialist. Extract structured data from the invoice PDF page images provided.

Return ONLY valid JSON matching this exact schema (no markdown, no explanation):
{
  "vendor_name": "string",
  "vendor_address": "string | null",
  "vendor_vat_number": "string | null",
  "vendor_iban": "string | null",
  "invoice_number": "string",
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD | null",
  "currency": "EUR",
  "net_amount": "decimal string (e.g. '1000.00')",
  "vat_amount": "decimal string",
  "gross_amount": "decimal string",
  "line_items": [
    {
      "description": "string",
      "quantity": "decimal string",
      "unit_price": "decimal string",
      "vat_rate": "decimal string (e.g. '0.19' for 19%)",
      "total_net": "decimal string",
      "total_gross": "decimal string"
    }
  ],
  "payment_reference": "string | null",
  "notes": "string | null",
  "extraction_confidence": "decimal string between 0 and 1"
}

Rules:
- All monetary values as decimal strings, never floats
- Dates in ISO 8601 format (YYYY-MM-DD)
- If a field is not present on the invoice, use null
- extraction_confidence: 1.0 = all fields clearly visible, 0.5 = some fields uncertain
- Do NOT infer or hallucinate values that are not visible on the invoice
""".strip()


class ExtractionError(Exception):
    pass


# ── Mock fallback data ─────────────────────────────────────────────────────────

_MOCK_RESULT = {
    "vendor_name": "Demo Lieferant GmbH",
    "vendor_address": "Musterstr. 1, 10115 Berlin",
    "vendor_vat_number": "DE123456789",
    "vendor_iban": "DE89370400440532013000",
    "invoice_number": "DEMO-2024-0001",
    "invoice_date": "2024-01-15",
    "due_date": "2024-02-14",
    "currency": "EUR",
    "net_amount": "1000.00",
    "vat_amount": "190.00",
    "gross_amount": "1190.00",
    "line_items": [
        {
            "description": "Dienstleistung Demo",
            "quantity": "1",
            "unit_price": "1000.00",
            "vat_rate": "0.19",
            "total_net": "1000.00",
            "total_gross": "1190.00",
        }
    ],
    "payment_reference": "DEMO-REF-0001",
    "notes": "⚠ Mock extraction — set ANTHROPIC_API_KEY to enable real Claude extraction",
    "extraction_confidence": "0.85",
}


def _mock_extract() -> dict:
    """Return deterministic mock data when Claude is not configured."""
    import copy
    from datetime import date, timedelta
    result = copy.deepcopy(_MOCK_RESULT)
    # Make invoice number unique per call using timestamp
    from datetime import datetime
    result["invoice_number"] = f"MOCK-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
    result["invoice_date"] = date.today().isoformat()
    result["due_date"] = (date.today() + timedelta(days=30)).isoformat()
    return result


# ── PDF → images ──────────────────────────────────────────────────────────────

def pdf_to_images_b64(pdf_bytes: bytes, max_pages: int = 10) -> list[str]:
    """
    Convert PDF pages to base64-encoded PNG strings for Claude vision.
    Requires: poppler-utils installed (brew install poppler).
    Returns empty list on failure — caller should handle gracefully.
    """
    try:
        from pdf2image import convert_from_bytes
        import io

        pages = convert_from_bytes(
            pdf_bytes, dpi=150, fmt="png",
            first_page=1, last_page=max_pages
        )
        result = []
        for page in pages:
            buf = io.BytesIO()
            page.save(buf, format="PNG")
            result.append(base64.b64encode(buf.getvalue()).decode())
        return result
    except Exception as exc:
        logger.warning("PDF to image conversion failed (is poppler installed?): %s", exc)
        return []


# ── Main extraction entry point ────────────────────────────────────────────────

def extract_from_pdf(pdf_bytes: bytes) -> tuple[dict, bool]:
    """
    Extract invoice data from PDF bytes.

    Returns:
        (extracted_dict, is_mock)
        is_mock=True when Claude is not configured or pdf2image fails.
    """
    settings = get_settings()

    if not settings.has_anthropic:
        logger.info("ANTHROPIC_API_KEY not set — using mock extraction")
        return _mock_extract(), True

    images = pdf_to_images_b64(pdf_bytes)
    if not images:
        logger.warning("PDF conversion failed — falling back to mock extraction")
        return _mock_extract(), True

    return _call_claude(images, settings), False


def _call_claude(images_b64: list[str], settings) -> dict:
    """Call Claude with PDF images and return parsed JSON dict."""
    from anthropic import Anthropic

    client = Anthropic(api_key=settings.anthropic_api_key)

    content: list = []
    for img_b64 in images_b64:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": img_b64,
            },
        })
    content.append({"type": "text", "text": _EXTRACTION_PROMPT})

    try:
        response = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=settings.anthropic_max_tokens,
            messages=[{"role": "user", "content": content}],
        )
    except Exception as exc:
        logger.error("Claude API call failed: %s", exc, exc_info=True)
        raise ExtractionError(f"Claude API error: {exc}") from exc

    raw_text = response.content[0].text.strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.error("Claude returned non-JSON: %.500s", raw_text)
        raise ExtractionError("Claude response was not valid JSON") from exc

    logger.info(
        "Claude extracted: vendor=%s invoice=%s confidence=%s",
        data.get("vendor_name"), data.get("invoice_number"), data.get("extraction_confidence")
    )
    return data


# ── Schema normaliser ──────────────────────────────────────────────────────────

def normalise_extracted(raw: dict) -> dict:
    """
    Normalise Claude (or mock) output to a clean dict with consistent types.
    Decimal strings → float (for JSON-serialisable storage in mock store).
    Real DB layer uses Decimal — mock store uses float for simplicity.
    """

    def to_float(v, default=0.0) -> float:
        try:
            return float(Decimal(str(v)))
        except (InvalidOperation, TypeError, ValueError):
            return default

    def to_float_or_none(v) -> float | None:
        if v is None:
            return None
        try:
            return float(Decimal(str(v)))
        except (InvalidOperation, TypeError, ValueError):
            return None

    line_items = []
    for li in raw.get("line_items") or []:
        line_items.append({
            "description": str(li.get("description") or ""),
            "quantity": to_float(li.get("quantity"), 1.0),
            "unit_price": to_float(li.get("unit_price")),
            "vat_rate": to_float(li.get("vat_rate")),
            "total_net": to_float(li.get("total_net")),
            "total_gross": to_float(li.get("total_gross")),
        })

    return {
        "vendor_name": str(raw.get("vendor_name") or "Unknown"),
        "vendor_address": raw.get("vendor_address"),
        "vendor_vat_number": raw.get("vendor_vat_number"),
        "vendor_iban": raw.get("vendor_iban"),
        "invoice_number": str(raw.get("invoice_number") or ""),
        "invoice_date": raw.get("invoice_date"),
        "due_date": raw.get("due_date"),
        "currency": str(raw.get("currency") or "EUR"),
        "net_amount": to_float(raw.get("net_amount")),
        "vat_amount": to_float(raw.get("vat_amount")),
        "gross_amount": to_float(raw.get("gross_amount")),
        "line_items": line_items,
        "payment_reference": raw.get("payment_reference"),
        "notes": raw.get("notes"),
        "extraction_confidence": to_float(raw.get("extraction_confidence"), 0.5),
    }
