"""
Invoice processing pipeline.

Flow for BOTH Gmail and manual upload:
  PDF bytes + S3 URL
    → [1] Claude extraction          (mock fallback if no API key)
    → [2] Local validation
    → [3] D365FO duplicate check     (warning only, never blocks)
    → [4] In-memory batch dedup      (catches same-batch duplicates)
    → [5] Save to store as "extracted"

No "pending" status. Invoice is written to store only after extraction
succeeds. On extraction failure → status = "error".
"""
from __future__ import annotations
import logging
import uuid
from datetime import datetime
from typing import Any

from app.services.ai_extractor import extract_from_pdf, normalise_extracted
from app.services.validator import validate_extracted
from app.services.duplicate_checker import build_duplicate_warnings
from app import mock_data as store

logger = logging.getLogger(__name__)


class PipelineError(Exception):
    pass


def process_pdf(
    pdf_bytes: bytes,
    original_filename: str,
    pdf_url: str,
    source: str = "upload",           # "upload" | "gmail"
    gmail_message_id: str | None = None,
    gmail_sender: str | None = None,
) -> str:
    """
    Run the full invoice processing pipeline.
    pdf_url is the already-uploaded S3 URL (or Gmail URL).
    PDF bytes are used only for Claude extraction, then discarded.
    Returns the invoice ID.
    """
    inv_id = f"inv-{uuid.uuid4().hex[:12]}"
    logger.info(
        "Pipeline start: id=%s file=%s source=%s url=%s",
        inv_id, original_filename, source, pdf_url
    )

    # ── Step 1: Claude extraction ─────────────────────────────────────────────
    pipeline_notes: list[str] = []
    try:
        raw_data, is_mock = extract_from_pdf(pdf_bytes)
        extracted = normalise_extracted(raw_data)
        if is_mock:
            pipeline_notes.append("⚠ Mock extraction — set ANTHROPIC_API_KEY for real extraction")
        logger.info(
            "Extraction OK: vendor=%s invoice_nr=%s confidence=%.0f%%",
            extracted.get("vendor_name"),
            extracted.get("invoice_number"),
            (extracted.get("extraction_confidence", 0) or 0) * 100,
        )
    except Exception as exc:
        logger.error("Extraction failed for %s: %s", inv_id, exc, exc_info=True)
        _save(inv_id, {
            "status": "error",
            "original_filename": original_filename,
            "pdf_url": pdf_url,
            "source": source,
            "gmail_message_id": gmail_message_id,
            "gmail_sender": gmail_sender,
            "extracted_data": None,
            "validation_warnings": [],
            "rejection_reason": None,
            "d365_invoice_id": None,
            "approved_by": None,
            "approved_at": None,
            "pipeline_notes": [f"Extraction failed: {exc}"],
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        })
        raise PipelineError(f"Extraction failed: {exc}") from exc

    # ── Step 2: Local validation ──────────────────────────────────────────────
    validation = validate_extracted(extracted)
    warnings: list[dict] = validation.to_list()

    # ── Steps 3 + 4: Duplicate checks (D365FO + in-memory batch) ─────────────
    dup_warnings = build_duplicate_warnings(
        vendor_name=extracted.get("vendor_name", ""),
        invoice_number=extracted.get("invoice_number", ""),
        exclude_id=inv_id,
    )
    warnings.extend(dup_warnings)

    # ── Step 5: Save as "extracted" ───────────────────────────────────────────
    _save(inv_id, {
        "status": "extracted",
        "original_filename": original_filename,
        "pdf_url": pdf_url,
        "source": source,
        "gmail_message_id": gmail_message_id,
        "gmail_sender": gmail_sender,
        "extracted_data": extracted,
        "validation_warnings": warnings,
        "rejection_reason": None,
        "d365_invoice_id": None,
        "approved_by": None,
        "approved_at": None,
        "pipeline_notes": pipeline_notes,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    })

    logger.info(
        "Pipeline complete: id=%s status=extracted warnings=%d (errors=%d dups=%d)",
        inv_id,
        len(warnings),
        sum(1 for w in warnings if w.get("severity") == "error"),
        sum(1 for w in warnings if w.get("severity") == "duplicate"),
    )
    return inv_id


def _save(inv_id: str, data: dict[str, Any]) -> None:
    """Write a new invoice record to the in-memory store."""
    data["id"] = inv_id
    store.add_invoice(data)
