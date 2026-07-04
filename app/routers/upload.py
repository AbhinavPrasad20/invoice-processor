"""
File upload route.

Validates file type (PDF only), size limit, stores to R2,
creates invoice record in DB, and enqueues AI extraction as a background task.
"""
from __future__ import annotations
import logging
import magic
import uuid
from fastapi import APIRouter, UploadFile, File, Request, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.config import get_settings
from app.database import get_supabase_client
from app.storage import upload_pdf
from app.services.ai_extractor import AIExtractor, ExtractionError
from app.services.validator import validate_invoice
from app.services.duplicate_checker import check_duplicates
from app.models.invoice import InvoiceStatus, ExtractedInvoiceData

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/upload", tags=["upload"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def upload_page(request: Request):
    return templates.TemplateResponse("upload.html", {"request": request})


@router.post("/", response_class=HTMLResponse)
async def upload_invoice(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    settings = get_settings()

    # 1. Read and validate file
    data = await file.read()
    if len(data) > settings.max_pdf_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_pdf_size_mb} MB limit",
        )

    mime = magic.from_buffer(data, mime=True)
    if mime != "application/pdf":
        raise HTTPException(
            status_code=415,
            detail=f"Only PDF files are accepted. Received: {mime}",
        )

    # 2. Store in R2
    invoice_id = uuid.uuid4()
    r2_key = f"invoices/{invoice_id}/{file.filename}"
    upload_pdf(r2_key, data)

    # 3. Create DB record
    client = get_supabase_client()
    client.table("invoices").insert(
        {
            "id": str(invoice_id),
            "status": InvoiceStatus.PENDING,
            "r2_key": r2_key,
            "original_filename": file.filename,
            "source": "upload",
        }
    ).execute()

    # 4. Queue extraction as background task (non-blocking)
    background_tasks.add_task(_run_extraction, str(invoice_id), data)

    return templates.TemplateResponse(
        "partials/upload_success.html",
        {"request": request, "invoice_id": str(invoice_id)},
    )


async def _run_extraction(invoice_id: str, pdf_bytes: bytes) -> None:
    """Background task: extract → validate → duplicate check → update DB."""
    client = get_supabase_client()
    extractor = AIExtractor()

    try:
        extracted = await extractor.extract(pdf_bytes)
    except ExtractionError as exc:
        logger.error("Extraction failed for %s: %s", invoice_id, exc)
        client.table("invoices").update(
            {"status": InvoiceStatus.REJECTED, "rejection_reason": f"AI extraction failed: {exc}"}
        ).eq("id", invoice_id).execute()
        return

    # Validate
    validation = validate_invoice(extracted)

    # Duplicate check
    dup_result = await check_duplicates(extracted)
    if dup_result.is_duplicate:
        client.table("invoices").update(
            {
                "status": InvoiceStatus.DUPLICATE,
                "extracted_data": extracted.model_dump(mode="json"),
                "rejection_reason": dup_result.notes,
            }
        ).eq("id", invoice_id).execute()
        return

    new_status = InvoiceStatus.EXTRACTED if validation.is_valid else InvoiceStatus.REJECTED
    client.table("invoices").update(
        {
            "status": new_status,
            "extracted_data": extracted.model_dump(mode="json"),
            "rejection_reason": "; ".join(validation.errors) if not validation.is_valid else None,
        }
    ).eq("id", invoice_id).execute()
