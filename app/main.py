"""
Invoice Processor — FastAPI application.
"""
from __future__ import annotations
import json
import logging
import copy
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Request, Form, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import mock_data as db
from app.i18n import get_translator
from app.config import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.scheduler import start_scheduler, stop_scheduler
    start_scheduler()
    logger.info("Invoice Processor started")
    yield
    stop_scheduler()
    logger.info("Invoice Processor stopped")


settings = get_settings()

app = FastAPI(title="Invoice Processor", lifespan=lifespan, docs_url="/api/docs")
app.add_middleware(SessionMiddleware, secret_key=settings.app_secret_key)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_lang(request: Request) -> str:
    return request.session.get("lang", settings.app_default_language)


def get_user(request: Request) -> dict | None:
    return request.session.get("user")


def base_ctx(request: Request) -> dict:
    lang = get_lang(request)
    user = get_user(request)
    t = get_translator(lang)
    stats = db.get_stats()
    return {
        "request": request,
        "lang": lang,
        "t": t,
        "current_user": type("U", (), user)() if user else None,
        "dev_mode": request.session.get("dev_mode", False),
        "extracted_count": stats.get("extracted", 0),
        "stats": stats,
    }


def to_ns(obj):
    """Recursively convert dicts → namespace objects for Jinja2 dot-access."""
    if isinstance(obj, dict):
        ns = type("NS", (), {})()
        for k, v in obj.items():
            setattr(ns, k, to_ns(v))
        return ns
    if isinstance(obj, list):
        return [to_ns(i) for i in obj]
    return obj


def greet(lang: str) -> str:
    h = datetime.now().hour
    t = get_translator(lang)
    if h < 12:
        return t("dash.greeting_morning")
    if h < 17:
        return t("dash.greeting_day")
    return t("dash.greeting_evening")


# ── Auth ──────────────────────────────────────────────────────────────────────

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str | None = None):
    lang = get_lang(request)
    t = get_translator(lang)
    if get_user(request):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "lang": lang, "t": t, "error": error})


@app.post("/login")
async def login_submit(request: Request, email: Annotated[str, Form()], password: Annotated[str, Form()]):
    matched = next((u for u in db.MOCK_USERS.values() if u["email"].lower() == email.lower()), None)
    if not matched:
        lang = get_lang(request)
        t = get_translator(lang)
        return templates.TemplateResponse("login.html", {"request": request, "lang": lang, "t": t, "error": True, "email": email})
    request.session["user"] = matched
    request.session["dev_mode"] = False
    return RedirectResponse("/", status_code=302)


@app.get("/dev-login")
async def dev_login(request: Request, role: str = "admin"):
    user = db.MOCK_USERS.get(role, db.MOCK_USERS["admin"])
    request.session["user"] = user
    request.session["dev_mode"] = True
    return RedirectResponse("/", status_code=302)


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=302)


@app.post("/set-lang")
async def set_lang(request: Request, lang: Annotated[str, Form()]):
    if lang in ("de", "en"):
        request.session["lang"] = lang
    return RedirectResponse(request.headers.get("referer", "/"), status_code=302)


# ── Dashboard ──────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    if not get_user(request):
        return RedirectResponse("/login", status_code=302)
    ctx = base_ctx(request)
    validated_value = db.get_validated_value()
    lang = ctx["lang"]
    formatted = f"{validated_value:,.2f} EUR".replace(",", "X").replace(".", ",").replace("X", ".")
    ctx.update({
        "greeting": greet(lang),
        "recent": [to_ns(copy.deepcopy(i)) for i in db.get_all()[:5]],
        "formatted_validated_value": formatted,
    })
    return templates.TemplateResponse("dashboard.html", ctx)


# ── Invoice list ───────────────────────────────────────────────────────────────

@app.get("/invoices", response_class=HTMLResponse)
async def invoice_list(request: Request, status: str = "all", search: str = ""):
    if not get_user(request):
        return RedirectResponse("/login", status_code=302)
    ctx = base_ctx(request)
    all_invoices = db.get_all()
    counts: dict[str, int] = {"all": len(all_invoices)}
    for inv in all_invoices:
        counts[inv["status"]] = counts.get(inv["status"], 0) + 1

    ctx.update({
        "invoices": [to_ns(copy.deepcopy(i)) for i in db.get_all(
            status=status if status != "all" else None,
            search=search or None,
        )],
        "status_filter": status,
        "search": search,
        "counts": counts,
    })
    return templates.TemplateResponse("invoice_list.html", ctx)


# ── Invoice detail ─────────────────────────────────────────────────────────────

@app.get("/invoices/{invoice_id}", response_class=HTMLResponse)
async def invoice_detail(request: Request, invoice_id: str):
    if not get_user(request):
        return RedirectResponse("/login", status_code=302)
    inv = db.get_by_id(invoice_id)
    if not inv:
        return RedirectResponse("/invoices", status_code=302)
    ctx = base_ctx(request)
    ctx["inv"] = to_ns(copy.deepcopy(inv))
    return templates.TemplateResponse("invoice_detail.html", ctx)


@app.post("/invoices/{invoice_id}/approve", response_class=HTMLResponse)
async def approve_invoice(request: Request, invoice_id: str):
    user = get_user(request)
    if not user or user["role"] not in ("approver", "admin"):
        raise HTTPException(status_code=403)
    t = get_translator(get_lang(request))
    db.approve(invoice_id, user["full_name"])
    return templates.TemplateResponse(
        "partials/approve_result.html",
        {"request": request, "message": t("detail.approved_toast")},
        headers={"HX-Trigger-After-Swap": json.dumps({"toast": t("detail.approved_toast")})},
    )


@app.post("/invoices/{invoice_id}/reject", response_class=HTMLResponse)
async def reject_invoice(request: Request, invoice_id: str, reason: Annotated[str, Form()] = ""):
    user = get_user(request)
    if not user or user["role"] not in ("approver", "admin"):
        raise HTTPException(status_code=403)
    t = get_translator(get_lang(request))
    db.reject(invoice_id, reason)
    return templates.TemplateResponse(
        "partials/reject_result.html",
        {"request": request, "message": t("detail.rejected_toast")},
        headers={"HX-Trigger-After-Swap": json.dumps({"toast": t("detail.rejected_toast")})},
    )


# ── Invoice status poll (for upload progress UI) ────────────────────────────────

@app.get("/invoices/{invoice_id}/status")
async def invoice_status(request: Request, invoice_id: str):
    """Lightweight JSON endpoint — called by upload UI to poll pipeline progress."""
    if not get_user(request):
        raise HTTPException(status_code=401)
    inv = db.get_by_id(invoice_id)
    if not inv:
        raise HTTPException(status_code=404)
    return {
        "id": invoice_id,
        "status": inv["status"],
        "vendor": (inv.get("extracted_data") or {}).get("vendor_name"),
        "invoice_number": (inv.get("extracted_data") or {}).get("invoice_number"),
        "warnings": len(inv.get("validation_warnings") or []),
        "pipeline_notes": inv.get("pipeline_notes") or [],
    }


# ── PDF pre-signed URL ──────────────────────────────────────────────────────────

@app.get("/invoices/{invoice_id}/pdf-url")
async def get_pdf_url(request: Request, invoice_id: str):
    """Return a (pre-signed) URL to view the PDF in the browser."""
    if not get_user(request):
        raise HTTPException(status_code=401)
    inv = db.get_by_id(invoice_id)
    if not inv:
        raise HTTPException(status_code=404)
    pdf_url = inv.get("pdf_url")
    if not pdf_url:
        raise HTTPException(status_code=404, detail="No PDF URL recorded for this invoice")

    from app.storage import get_presigned_url
    presigned = get_presigned_url(pdf_url)
    return {"url": presigned or pdf_url, "original": pdf_url}


# ── Upload ────────────────────────────────────────────────────────────────────

@app.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request):
    if not get_user(request):
        return RedirectResponse("/login", status_code=302)
    return templates.TemplateResponse("upload.html", base_ctx(request))


@app.post("/upload-pdf")
async def upload_pdf_endpoint(request: Request, file: UploadFile = File(...)):
    """
    Accept a real PDF file upload:
      1. Read bytes from the multipart upload
      2. Upload to S3 (or mock URL if S3 not configured)
      3. Run full pipeline (Claude extraction → validation → D365 dup check)
      4. Return invoice_id for the UI to poll /invoices/{id}/status

    This endpoint processes synchronously (runs pipeline in a thread).
    For large PDFs Claude may take 15–30 s; acceptable for an internal tool.
    """
    import asyncio
    from app.storage import upload_pdf
    from app.services.pipeline import process_pdf, PipelineError

    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401)

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        return JSONResponse({"error": "Only PDF files are accepted"}, status_code=400)

    pdf_bytes = await file.read()
    if len(pdf_bytes) > settings.max_pdf_size_bytes:
        return JSONResponse(
            {"error": f"File exceeds maximum size of {settings.max_pdf_size_mb} MB"},
            status_code=413,
        )
    if len(pdf_bytes) < 100:
        return JSONResponse({"error": "File appears empty or corrupt"}, status_code=400)

    try:
        # Upload to S3 first (returns mock URL if not configured)
        pdf_url = await asyncio.to_thread(upload_pdf, pdf_bytes, file.filename)

        # Run pipeline in background thread so we don't block the event loop
        inv_id = await asyncio.to_thread(
            process_pdf,
            pdf_bytes,
            file.filename,
            pdf_url,
            "upload",
        )
        return JSONResponse({"invoice_id": inv_id, "status": "extracted"})
    except PipelineError as exc:
        logger.error("Upload pipeline error: %s", exc)
        return JSONResponse({"error": str(exc)}, status_code=500)
    except Exception as exc:
        logger.error("Upload unexpected error: %s", exc, exc_info=True)
        return JSONResponse({"error": "Internal server error"}, status_code=500)


# ── Export ────────────────────────────────────────────────────────────────────

@app.get("/export", response_class=HTMLResponse)
async def export_page(request: Request):
    if not get_user(request):
        return RedirectResponse("/login", status_code=302)
    ctx = base_ctx(request)
    ctx["validated"] = [to_ns(copy.deepcopy(i)) for i in db.get_all(status="validated")]
    return templates.TemplateResponse("export.html", ctx)


@app.post("/export/sepa")
async def export_sepa(request: Request):
    """Generate and download SEPA XML pain.001.001.03 for selected validated invoices."""
    user = get_user(request)
    if not user:
        raise HTTPException(status_code=401)

    body = await request.json()
    invoice_ids: list[str] = body.get("invoice_ids", [])
    fmt: str = body.get("format", "sepa")

    invoices = [i for i in db.get_all(status="validated") if i["id"] in invoice_ids]
    if not invoices:
        return JSONResponse({"error": "No validated invoices for the given IDs"}, status_code=400)

    db.mark_exported(invoice_ids)

    if fmt == "csv":
        lines = ["IBAN,BIC,Name,Amount,Currency,Reference,InvoiceNumber"]
        for inv in invoices:
            d = inv.get("extracted_data") or {}
            lines.append(
                f"{d.get('vendor_iban', '') or ''},,{d.get('vendor_name', '')},"
                f"{d.get('gross_amount', 0):.2f},{d.get('currency', 'EUR')},"
                f"{d.get('payment_reference', '') or ''},{d.get('invoice_number', '')}"
            )
        content = "\n".join(lines).encode("utf-8")
        fname = f"bank_export_{datetime.now().strftime('%Y%m%d')}.csv"
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # SEPA XML (simplified pain.001.001.03)
    total = sum((i.get("extracted_data") or {}).get("gross_amount", 0) for i in invoices)
    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- SEPA XML pain.001.001.03 | {len(invoices)} payment(s) | Total: {total:.2f} EUR -->',
        '<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.03">',
        "  <CstmrCdtTrfInitn>",
    ]
    for inv in invoices:
        d = inv.get("extracted_data") or {}
        xml_lines.append(
            f'    <PmtInf id="{inv["id"]}" amt="{d.get("gross_amount", 0):.2f}"'
            f' ccy="{d.get("currency", "EUR")}"'
            f' iban="{(d.get("vendor_iban") or "").replace(" ", "")}"'
            f' name="{d.get("vendor_name", "")}"'
            f' ref="{d.get("payment_reference") or d.get("invoice_number", "")}" />'
        )
    xml_lines += ["  </CstmrCdtTrfInitn>", "</Document>"]
    content = "\n".join(xml_lines).encode("utf-8")
    fname = f"sepa_export_{datetime.now().strftime('%Y%m%d')}.xml"
    return Response(
        content=content,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ── Health ─────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    from app.scheduler import get_jobs_status
    return {
        "status": "ok",
        "env": settings.app_env,
        "invoices_in_store": len(db.get_all()),
        "integrations": {
            "claude": settings.has_anthropic,
            "s3": settings.has_s3,
            "gmail": settings.has_gmail,
            "d365": settings.has_d365,
        },
        "scheduler_jobs": get_jobs_status(),
    }
