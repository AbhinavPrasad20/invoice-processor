"""
Export routes: SEPA XML, Bank CSV, Dynamics 365 push.
Only VALIDATED invoices can be exported.
"""
from __future__ import annotations
import logging
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from app.database import get_supabase_client
from app.models.invoice import InvoiceRecord, InvoiceStatus
from app.services.sepa_exporter import export_sepa_xml, export_bank_csv

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/export", tags=["export"])


def _fetch_validated_invoices(invoice_ids: list[str]) -> list[dict]:
    client = get_supabase_client()
    result = (
        client.table("invoices")
        .select("*")
        .in_("id", invoice_ids)
        .eq("status", InvoiceStatus.VALIDATED)
        .execute()
    )
    return result.data or []


@router.post("/sepa-xml")
async def export_sepa(invoice_ids: list[str] = Query(...)):
    records = _fetch_validated_invoices(invoice_ids)
    if not records:
        raise HTTPException(status_code=404, detail="No validated invoices found for given IDs")

    invoices = [InvoiceRecord(**r) for r in records]
    xml_bytes = export_sepa_xml(invoices)

    _mark_exported(invoice_ids)

    return Response(
        content=xml_bytes,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=sepa_payment.xml"},
    )


@router.post("/bank-csv")
async def export_csv(invoice_ids: list[str] = Query(...)):
    records = _fetch_validated_invoices(invoice_ids)
    if not records:
        raise HTTPException(status_code=404, detail="No validated invoices found for given IDs")

    invoices = [InvoiceRecord(**r) for r in records]
    csv_text = export_bank_csv(invoices)

    _mark_exported(invoice_ids)

    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=bank_transfers.csv"},
    )


def _mark_exported(invoice_ids: list[str]) -> None:
    client = get_supabase_client()
    client.table("invoices").update({"status": InvoiceStatus.EXPORTED}).in_(
        "id", invoice_ids
    ).execute()
