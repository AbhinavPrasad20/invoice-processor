from decimal import Decimal
from datetime import date, datetime
from uuid import uuid4
from lxml import etree
from app.services.sepa_exporter import export_sepa_xml, export_bank_csv
from app.models.invoice import InvoiceRecord, InvoiceStatus, ExtractedInvoiceData, Currency


def _make_record() -> InvoiceRecord:
    return InvoiceRecord(
        id=uuid4(),
        status=InvoiceStatus.VALIDATED,
        r2_key="invoices/test/invoice.pdf",
        original_filename="invoice.pdf",
        source="upload",
        created_at=datetime.now(),
        updated_at=datetime.now(),
        extracted_data=ExtractedInvoiceData(
            vendor_name="Test Lieferant GmbH",
            invoice_number="INV-2024-001",
            invoice_date=date(2024, 1, 15),
            currency=Currency.EUR,
            net_amount=Decimal("840.34"),
            vat_amount=Decimal("159.66"),
            gross_amount=Decimal("1000.00"),
            vendor_iban="DE89370400440532013000",
            payment_reference="REF-001",
            extraction_confidence=Decimal("0.95"),
        ),
    )


def test_sepa_xml_is_valid_xml():
    xml = export_sepa_xml([_make_record()])
    root = etree.fromstring(xml)
    assert root is not None


def test_sepa_xml_contains_iban():
    xml = export_sepa_xml([_make_record()])
    assert b"DE89370400440532013000" in xml


def test_sepa_xml_correct_amount():
    xml = export_sepa_xml([_make_record()])
    assert b"1000.00" in xml


def test_bank_csv_has_header():
    csv = export_bank_csv([_make_record()])
    assert csv.startswith("IBAN,BIC,Name,Amount")


def test_bank_csv_has_iban():
    csv = export_bank_csv([_make_record()])
    assert "DE89370400440532013000" in csv
