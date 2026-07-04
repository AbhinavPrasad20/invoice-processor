"""
D365 Finance & Operations duplicate invoice checker.

Uses OData REST API to query VendorInvoiceHeadersV2 in D365FO.
Auth: Azure AD client credentials flow (app-to-app, no user login required).
Token is cached in-process and refreshed automatically before expiry.

Design decisions:
  - Duplicate = WARNING only, never auto-rejection. Human decides.
  - D365 unavailable = warning added, invoice not blocked.
  - Token cached for (expires_in - 60) seconds to avoid edge-case expiry.
  - Also checks in-memory store for same-batch duplicates (two emails,
    same vendor, same invoice number, arriving in the same 6-hour run).
"""
from __future__ import annotations
import logging
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)


# ── Token cache ───────────────────────────────────────────────────────────────

@dataclass
class _CachedToken:
    access_token: str
    expires_at: float   # unix timestamp


_token_cache: _CachedToken | None = None


def _get_token() -> str | None:
    """
    Fetch or return a cached Azure AD Bearer token for D365FO.
    Returns None if D365 is not configured or auth fails.
    """
    global _token_cache
    from app.config import get_settings
    settings = get_settings()

    if not settings.has_d365:
        return None

    now = time.time()
    if _token_cache and now < _token_cache.expires_at:
        return _token_cache.access_token

    # Request new token
    try:
        import httpx
        url = f"https://login.microsoftonline.com/{settings.d365_tenant_id}/oauth2/token"
        data = {
            "grant_type": "client_credentials",
            "client_id": settings.d365_client_id,
            "client_secret": settings.d365_client_secret,
            "resource": settings.d365_environment_url,
        }
        resp = httpx.post(url, data=data, timeout=10)
        resp.raise_for_status()
        payload = resp.json()
        expires_in = int(payload.get("expires_in", 3600))
        _token_cache = _CachedToken(
            access_token=payload["access_token"],
            expires_at=now + expires_in - 60,   # refresh 60s before actual expiry
        )
        logger.info("D365FO token acquired (expires in %ds)", expires_in)
        return _token_cache.access_token
    except Exception as exc:
        logger.error("D365FO auth failed: %s", exc, exc_info=True)
        _token_cache = None
        return None


# ── D365FO OData query ────────────────────────────────────────────────────────

def check_d365_duplicate(invoice_number: str) -> dict | None:
    """
    Query D365FO VendorInvoiceHeadersV2 for a matching invoice number.

    Returns:
        dict with {d365_invoice_id, status} if found
        None if not found or D365 unavailable
    Raises:
        D365CheckUnavailable if the service cannot be reached
    """
    from app.config import get_settings
    settings = get_settings()

    token = _get_token()
    if not token:
        raise D365CheckUnavailable("D365FO not configured or auth failed")

    if not invoice_number:
        return None

    try:
        import httpx
        base = settings.d365_environment_url.rstrip("/")
        url = f"{base}/data/VendorInvoiceHeadersV2"
        params = {
            "$filter": f"InvoiceNumber eq '{invoice_number}'",
            "$count": "true",
            "$select": "InvoiceNumber,InvoiceAccount,InvoiceStatus,VendorInvoiceId",
            "$top": "1",
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
        }
        resp = httpx.get(url, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        records = data.get("value", [])
        if records:
            rec = records[0]
            logger.info(
                "D365FO duplicate found: invoice=%s d365_id=%s status=%s",
                invoice_number, rec.get("VendorInvoiceId"), rec.get("InvoiceStatus")
            )
            return {
                "d365_invoice_id": rec.get("VendorInvoiceId", ""),
                "invoice_account": rec.get("InvoiceAccount", ""),
                "invoice_status": rec.get("InvoiceStatus", ""),
            }
        return None
    except D365CheckUnavailable:
        raise
    except Exception as exc:
        logger.error("D365FO OData query failed for invoice %s: %s", invoice_number, exc, exc_info=True)
        raise D365CheckUnavailable(f"D365FO OData error: {exc}") from exc


class D365CheckUnavailable(Exception):
    """Raised when D365FO cannot be reached or auth fails."""


# ── In-memory batch dedup ─────────────────────────────────────────────────────

def check_store_duplicate(vendor_name: str, invoice_number: str, exclude_id: str) -> str | None:
    """
    Check the in-memory store for a duplicate within the current batch.
    Catches same-invoice-number from two emails arriving in the same 6-hour run.
    Returns the ID of the existing invoice if found, else None.
    """
    from app import mock_data as store
    if not vendor_name or not invoice_number:
        return None
    for inv in store.get_all():
        if inv["id"] == exclude_id:
            continue
        if inv["status"] in ("rejected",):
            continue
        d = inv.get("extracted_data") or {}
        if (
            str(d.get("vendor_name", "")).lower() == vendor_name.lower()
            and str(d.get("invoice_number", "")).lower() == invoice_number.lower()
        ):
            return inv["id"]
    return None


# ── Main entry point ──────────────────────────────────────────────────────────

def build_duplicate_warnings(
    vendor_name: str,
    invoice_number: str,
    exclude_id: str,
) -> list[dict]:
    """
    Run both D365FO and in-memory duplicate checks.
    Returns a list of warning dicts to append to validation_warnings.
    Never raises — all failures are turned into informational warnings.
    """
    warnings: list[dict] = []

    # 1. D365FO check
    try:
        d365_match = check_d365_duplicate(invoice_number)
        if d365_match:
            d365_id = d365_match.get("d365_invoice_id", "")
            d365_status = d365_match.get("invoice_status", "")
            warnings.append({
                "field": "duplicate_d365",
                "message_de": (
                    f"Mögliches Duplikat — Rechnung '{invoice_number}' existiert bereits "
                    f"in D365FO (ID: {d365_id}, Status: {d365_status})"
                ),
                "message_en": (
                    f"Possible duplicate — invoice '{invoice_number}' already exists "
                    f"in D365FO (ID: {d365_id}, status: {d365_status})"
                ),
                "severity": "duplicate",
            })
    except D365CheckUnavailable as exc:
        logger.warning("D365FO check skipped: %s", exc)
        warnings.append({
            "field": "duplicate_d365",
            "message_de": "D365FO-Duplikatprüfung nicht verfügbar — bitte manuell prüfen",
            "message_en": "D365FO duplicate check unavailable — please verify manually",
            "severity": "info",
        })

    # 2. In-memory same-batch check
    store_match = check_store_duplicate(vendor_name, invoice_number, exclude_id)
    if store_match:
        warnings.append({
            "field": "duplicate_batch",
            "message_de": (
                f"Mögliches Duplikat im aktuellen Batch — bereits verarbeitet als {store_match}"
            ),
            "message_en": (
                f"Possible duplicate in current batch — already processed as {store_match}"
            ),
            "severity": "duplicate",
        })

    return warnings
