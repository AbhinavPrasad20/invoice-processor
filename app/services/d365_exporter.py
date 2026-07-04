"""
Dynamics 365 Finance & Operations (D365FO) export service.

Produces CSV files in the D365FO Data Management Framework (DMF) format
for the "VendorInvoiceHeaderEntity" + "VendorInvoiceLinesEntity" entities.

Import path in D365FO:
  Workspaces → Data Management → Import
  → Entity: Vendor invoice headers / Vendor invoice lines
  → File format: CSV (UTF-8, comma-delimited)
  → First row headers: Yes

Two files are generated per export batch:
  1. vendor_invoices_headers_<date>.csv  — one row per invoice
  2. vendor_invoices_lines_<date>.csv    — one row per line item

Reference:
  https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/vendor-invoices-overview
"""
from __future__ import annotations
import csv
import io
import logging
from datetime import date, datetime

logger = logging.getLogger(__name__)

# ── D365FO vendor account mapping ──────────────────────────────────────────────
# In production this should come from the database. For now we use IBAN prefix.
# D365FO requires a vendor account code (like V00001) — map from IBAN or name.

_VENDOR_ACCOUNT_FALLBACK = "V00001"   # Default when no mapping found


def _derive_vendor_account(vendor_name: str, vendor_iban: str | None) -> str:
    """
    Derive D365FO vendor account code from available data.
    In production: look up from a vendor master table.
    For now: use first 6 alphanumeric chars of vendor name, uppercased.
    """
    code = "".join(c for c in (vendor_name or "") if c.isalnum())[:6].upper()
    return code or _VENDOR_ACCOUNT_FALLBACK


def _format_date(d: str | None) -> str:
    """Normalise date to MM/DD/YYYY for D365FO (US format expected by default DMF)."""
    if not d:
        return ""
    try:
        parsed = datetime.strptime(d[:10], "%Y-%m-%d")
        return parsed.strftime("%m/%d/%Y")
    except ValueError:
        return d


def export_d365fo_headers(invoices: list[dict]) -> str:
    """
    Generate D365FO VendorInvoiceHeaderEntity CSV.
    One row per invoice.

    Key columns (D365FO DMF field names):
      HEADERREFERENCE, VENDORACCOUNT, INVOICEDESCRIPTION,
      DOCUMENTDATE, DUEDATE, INVOICENUMBER, INVOICECURRENCY,
      VENDORINVOICETOTALAMOUNT, VENDORINVOICETOTALTAXAMOUNT,
      LEDGERDIMENSIONACCOUNT, PAYMTERMID, PAYMENTID
    """
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)

    writer.writerow([
        "HEADERREFERENCE",
        "VENDORACCOUNT",
        "INVOICEDESCRIPTION",
        "DOCUMENTDATE",
        "DUEDATE",
        "INVOICENUMBER",
        "INVOICECURRENCY",
        "VENDORINVOICETOTALAMOUNT",
        "VENDORINVOICETOTALTAXAMOUNT",
        "LEDGERDIMENSIONACCOUNT",
        "PAYMTERMID",
        "PAYMENTID",
        "VENDORIBAN",
        "VENDORVATID",
        "SOURCEFILENAME",
        "PROCESSEDAT",
    ])

    for inv in invoices:
        d = inv.get("extracted_data") or {}
        if isinstance(d, dict):
            pass
        else:
            # Handle namespace objects
            d = vars(d) if hasattr(d, "__dict__") else {}

        vendor_account = _derive_vendor_account(
            d.get("vendor_name", ""),
            d.get("vendor_iban"),
        )
        header_ref = inv.get("id", "")

        writer.writerow([
            header_ref,                                      # HEADERREFERENCE
            vendor_account,                                  # VENDORACCOUNT
            f"Invoice {d.get('invoice_number', '')}",       # INVOICEDESCRIPTION
            _format_date(d.get("invoice_date")),            # DOCUMENTDATE
            _format_date(d.get("due_date")),                # DUEDATE
            d.get("invoice_number", ""),                    # INVOICENUMBER
            d.get("currency", "EUR"),                       # INVOICECURRENCY
            f"{d.get('gross_amount', 0):.2f}",              # VENDORINVOICETOTALAMOUNT
            f"{d.get('vat_amount', 0):.2f}",                # VENDORINVOICETOTALTAXAMOUNT
            "",                                              # LEDGERDIMENSIONACCOUNT (GL account — set in D365)
            "30D",                                           # PAYMTERMID (30-day terms default)
            d.get("payment_reference", "") or "",           # PAYMENTID
            (d.get("vendor_iban") or "").replace(" ", ""), # VENDORIBAN
            d.get("vendor_vat_number") or "",               # VENDORVATID
            inv.get("original_filename", ""),               # SOURCEFILENAME
            datetime.now(tz=__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),  # PROCESSEDAT
        ])
        logger.debug("D365FO header: %s → %s", header_ref, vendor_account)

    return buf.getvalue()


def export_d365fo_lines(invoices: list[dict]) -> str:
    """
    Generate D365FO VendorInvoiceLinesEntity CSV.
    One row per line item per invoice.

    Key columns:
      HEADERREFERENCE, LINENUM, ITEMDESCRIPTION,
      PROCUREMENTCATEGORY, QUANTITY, UNITPRICE,
      LINEAMOUNT, SALESTAXGROUP, ITEMSALESTAXGROUP
    """
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)

    writer.writerow([
        "HEADERREFERENCE",
        "LINENUM",
        "ITEMDESCRIPTION",
        "PROCUREMENTCATEGORY",
        "QUANTITY",
        "UNITPRICE",
        "LINEAMOUNT",
        "LINETAXAMOUNT",
        "SALESTAXGROUP",
        "ITEMSALESTAXGROUP",
        "CURRENCYCODE",
        "VATRATE",
    ])

    for inv in invoices:
        d = inv.get("extracted_data") or {}
        if not isinstance(d, dict):
            d = vars(d) if hasattr(d, "__dict__") else {}

        header_ref = inv.get("id", "")
        line_items = d.get("line_items") or []
        currency = d.get("currency", "EUR")

        if not line_items:
            # No line items — create a single summary line from invoice totals
            writer.writerow([
                header_ref,
                "1",
                f"Invoice {d.get('invoice_number', '')}",
                "SERVICES",
                "1",
                f"{d.get('net_amount', 0):.2f}",
                f"{d.get('net_amount', 0):.2f}",
                f"{d.get('vat_amount', 0):.2f}",
                "UST",
                "FULL",
                currency,
                "19",
            ])
            continue

        for num, li in enumerate(line_items, start=1):
            if isinstance(li, dict):
                pass
            else:
                li = vars(li) if hasattr(li, "__dict__") else {}

            vat_rate_pct = int(float(li.get("vat_rate", 0.19)) * 100)
            writer.writerow([
                header_ref,                                          # HEADERREFERENCE
                str(num),                                            # LINENUM
                li.get("description", f"Line {num}"),               # ITEMDESCRIPTION
                "SERVICES",                                          # PROCUREMENTCATEGORY
                f"{li.get('quantity', 1):.2f}",                     # QUANTITY
                f"{li.get('unit_price', 0):.2f}",                   # UNITPRICE
                f"{li.get('total_net', 0):.2f}",                    # LINEAMOUNT
                f"{(li.get('total_gross', 0) - li.get('total_net', 0)):.2f}",  # LINETAXAMOUNT
                "UST",                                               # SALESTAXGROUP
                "FULL",                                              # ITEMSALESTAXGROUP
                currency,                                            # CURRENCYCODE
                str(vat_rate_pct),                                   # VATRATE
            ])

    return buf.getvalue()


def export_d365fo_bundle(invoices: list[dict]) -> dict[str, bytes]:
    """
    Export both header and lines CSVs.
    Returns dict: { 'headers': bytes, 'lines': bytes }
    """
    today = date.today().strftime("%Y%m%d")
    headers_csv = export_d365fo_headers(invoices)
    lines_csv = export_d365fo_lines(invoices)
    logger.info(
        "D365FO export: %d invoices → headers=%d chars, lines=%d chars",
        len(invoices), len(headers_csv), len(lines_csv)
    )
    return {
        f"d365fo_invoice_headers_{today}.csv": headers_csv.encode("utf-8"),
        f"d365fo_invoice_lines_{today}.csv": lines_csv.encode("utf-8"),
    }
