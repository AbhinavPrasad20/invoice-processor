"""
Invoice CRUD and approval workflow routes.

HTMX-first: most routes return HTML fragments, not JSON.
JSON endpoints are prefixed with /api/ for integration use.
"""
from __future__ import annotations
import logging
from uuid import UUID
from fastapi import APIRouter, Request, HTTPException, BackgroundTasks, Depends
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from app.database import get_supabase_client
from app.models.invoice import InvoiceStatus, InvoiceUpdateRequest
from app.services.validator import validate_invoice
from app.services.duplicate_checker import check_duplicates

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/invoices", tags=["invoices"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def list_invoices(
    request: Request,
    status: str | None = None,
    page: int = 1,
    page_size: int = 25,
):
    client = get_supabase_client()
    query = client.table("invoices").select("*").order("created_at", desc=True)
    if status:
        query = query.eq("status", status)
    query = query.range((page - 1) * page_size, page * page_size - 1)
    result = query.execute()

    return templates.TemplateResponse(
        "invoice_list.html",
        {
            "request": request,
            "invoices": result.data,
            "current_status": status,
            "page": page,
        },
    )


@router.get("/{invoice_id}", response_class=HTMLResponse)
async def invoice_detail(request: Request, invoice_id: UUID):
    client = get_supabase_client()
    result = client.table("invoices").select("*").eq("id", str(invoice_id)).single().execute()
    if not result.data:
        raise HTTPException(status_code=404, detail="Invoice not found")

    return templates.TemplateResponse(
        "invoice_detail.html",
        {"request": request, "invoice": result.data},
    )


@router.post("/{invoice_id}/approve", response_class=HTMLResponse)
async def approve_invoice(request: Request, invoice_id: UUID):
    client = get_supabase_client()
    client.table("invoices").update({"status": InvoiceStatus.VALIDATED}).eq(
        "id", str(invoice_id)
    ).execute()
    return HTMLResponse(
        content=f'<span class="badge badge-success">Approved</span>',
        status_code=200,
    )


@router.post("/{invoice_id}/reject", response_class=HTMLResponse)
async def reject_invoice(request: Request, invoice_id: UUID):
    form = await request.form()
    reason = str(form.get("reason", ""))
    client = get_supabase_client()
    client.table("invoices").update(
        {"status": InvoiceStatus.REJECTED, "rejection_reason": reason}
    ).eq("id", str(invoice_id)).execute()
    return HTMLResponse(
        content=f'<span class="badge badge-error">Rejected</span>',
        status_code=200,
    )
