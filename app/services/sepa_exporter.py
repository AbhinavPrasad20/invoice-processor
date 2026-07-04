"""
SEPA XML (pain.001.001.03) and Bank CSV export service.

Uses lxml for schema-compliant XML generation.
All amounts use Decimal — never float.
"""
from __future__ import annotations
from decimal import Decimal
from datetime import datetime, date
from uuid import uuid4
from lxml import etree
from app.models.invoice import InvoiceRecord


_SEPA_NS = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"
_DEBTOR_NAME = "Your Company GmbH"
_DEBTOR_IBAN = "DE89370400440532013000"     # Replace via config in production
_DEBTOR_BIC = "COBADEFFXXX"


def export_sepa_xml(invoices: list[InvoiceRecord]) -> bytes:
    """Generate a SEPA Credit Transfer pain.001 XML for a list of approved invoices."""
    root = etree.Element("Document", nsmap={None: _SEPA_NS})
    cst_cdt_trf_initn = etree.SubElement(root, "CstmrCdtTrfInitn")

    # Group Header
    grp_hdr = etree.SubElement(cst_cdt_trf_initn, "GrpHdr")
    etree.SubElement(grp_hdr, "MsgId").text = str(uuid4())[:35]
    from datetime import timezone
    etree.SubElement(grp_hdr, "CreDtTm").text = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    etree.SubElement(grp_hdr, "NbOfTxs").text = str(len(invoices))

    total = sum(
        inv.extracted_data.gross_amount
        for inv in invoices
        if inv.extracted_data
    )
    etree.SubElement(grp_hdr, "CtrlSum").text = f"{total:.2f}"

    initg_pty = etree.SubElement(grp_hdr, "InitgPty")
    etree.SubElement(initg_pty, "Nm").text = _DEBTOR_NAME

    # Payment Information block
    pmt_inf = etree.SubElement(cst_cdt_trf_initn, "PmtInf")
    etree.SubElement(pmt_inf, "PmtInfId").text = str(uuid4())[:35]
    etree.SubElement(pmt_inf, "PmtMtd").text = "TRF"
    etree.SubElement(pmt_inf, "NbOfTxs").text = str(len(invoices))
    etree.SubElement(pmt_inf, "CtrlSum").text = f"{total:.2f}"

    pmt_tp_inf = etree.SubElement(pmt_inf, "PmtTpInf")
    svc_lvl = etree.SubElement(pmt_tp_inf, "SvcLvl")
    etree.SubElement(svc_lvl, "Cd").text = "SEPA"

    etree.SubElement(pmt_inf, "ReqdExctnDt").text = date.today().isoformat()

    dbtr = etree.SubElement(pmt_inf, "Dbtr")
    etree.SubElement(dbtr, "Nm").text = _DEBTOR_NAME
    dbtr_acct = etree.SubElement(pmt_inf, "DbtrAcct")
    dbtr_acct_id = etree.SubElement(dbtr_acct, "Id")
    etree.SubElement(dbtr_acct_id, "IBAN").text = _DEBTOR_IBAN
    dbtr_agt = etree.SubElement(pmt_inf, "DbtrAgt")
    fin_instn_id = etree.SubElement(dbtr_agt, "FinInstnId")
    etree.SubElement(fin_instn_id, "BIC").text = _DEBTOR_BIC

    for inv in invoices:
        if not inv.extracted_data:
            continue
        d = inv.extracted_data
        cdt_trf_tx_inf = etree.SubElement(pmt_inf, "CdtTrfTxInf")

        pmt_id = etree.SubElement(cdt_trf_tx_inf, "PmtId")
        etree.SubElement(pmt_id, "EndToEndId").text = (
            d.payment_reference or d.invoice_number
        )[:35]

        amt = etree.SubElement(cdt_trf_tx_inf, "Amt")
        etree.SubElement(amt, "InstdAmt", Ccy=d.currency).text = f"{d.gross_amount:.2f}"

        if d.vendor_iban:
            cdtr_agt = etree.SubElement(cdt_trf_tx_inf, "CdtrAgt")
            fin_id = etree.SubElement(cdtr_agt, "FinInstnId")
            etree.SubElement(fin_id, "Othr").text = "NOTPROVIDED"

        cdtr = etree.SubElement(cdt_trf_tx_inf, "Cdtr")
        etree.SubElement(cdtr, "Nm").text = d.vendor_name[:70]

        if d.vendor_iban:
            cdtr_acct = etree.SubElement(cdt_trf_tx_inf, "CdtrAcct")
            cdtr_acct_id = etree.SubElement(cdtr_acct, "Id")
            etree.SubElement(cdtr_acct_id, "IBAN").text = d.vendor_iban.replace(" ", "")

        rmt_inf = etree.SubElement(cdt_trf_tx_inf, "RmtInf")
        etree.SubElement(rmt_inf, "Ustrd").text = (
            d.payment_reference or d.invoice_number
        )[:140]

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


def export_bank_csv(invoices: list[InvoiceRecord]) -> str:
    """Generate a simple bank transfer CSV."""
    lines = ["IBAN,BIC,Name,Amount,Currency,Reference,InvoiceNumber"]
    for inv in invoices:
        if not inv.extracted_data:
            continue
        d = inv.extracted_data
        iban = (d.vendor_iban or "").replace(" ", "")
        ref = d.payment_reference or d.invoice_number
        lines.append(
            f"{iban},,{d.vendor_name},{d.gross_amount:.2f},{d.currency},{ref},{d.invoice_number}"
        )
    return "\n".join(lines)
