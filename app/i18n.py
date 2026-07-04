"""
Lightweight DE/EN translation system.
Usage: t = get_translator(lang); t("key")
"""
from __future__ import annotations

TRANSLATIONS: dict[str, dict[str, str]] = {
    # Navigation
    "nav.dashboard":   {"de": "Dashboard",        "en": "Dashboard"},
    "nav.invoices":    {"de": "Rechnungen",        "en": "Invoices"},
    "nav.upload":      {"de": "Hochladen",         "en": "Upload"},
    "nav.export":      {"de": "Export",            "en": "Export"},
    "nav.logout":      {"de": "Abmelden",          "en": "Log out"},

    # Auth
    "auth.title":      {"de": "Rechnungsverarbeitung", "en": "Invoice Processing"},
    "auth.subtitle":   {"de": "Internes System · Anmeldung erforderlich", "en": "Internal System · Login Required"},
    "auth.email":      {"de": "E-Mail",            "en": "Email"},
    "auth.password":   {"de": "Passwort",          "en": "Password"},
    "auth.login_btn":  {"de": "Anmelden",          "en": "Sign in"},
    "auth.logging_in": {"de": "Anmelden…",         "en": "Signing in…"},
    "auth.dev_bypass": {"de": "Entwickler-Bypass", "en": "Developer Bypass"},
    "auth.dev_role":   {"de": "Als welche Rolle einloggen?", "en": "Log in as which role?"},
    "auth.role_admin": {"de": "Admin",             "en": "Admin"},
    "auth.role_approver": {"de": "Genehmiger",     "en": "Approver"},
    "auth.role_viewer":{"de": "Betrachter",        "en": "Viewer"},
    "auth.test_accounts": {"de": "Testzugänge: anna.schmidt@firma.de (Admin) · max.mueller@firma.de (Genehmiger)", "en": "Test accounts: anna.schmidt@firma.de (Admin) · max.mueller@firma.de (Approver)"},
    "auth.error":      {"de": "Ungültige Anmeldedaten", "en": "Invalid credentials"},

    # Dashboard
    "dash.greeting_morning": {"de": "Guten Morgen", "en": "Good morning"},
    "dash.greeting_day":     {"de": "Guten Tag",    "en": "Good afternoon"},
    "dash.greeting_evening": {"de": "Guten Abend",  "en": "Good evening"},
    "dash.subtitle":   {"de": "Hier ist die Übersicht für heute.", "en": "Here is today's overview."},
    "dash.pending":    {"de": "Ausstehend",         "en": "Pending"},
    "dash.pending_sub":{"de": "Wartet auf KI-Extraktion", "en": "Awaiting AI extraction"},
    "dash.to_approve": {"de": "Zu genehmigen",      "en": "To approve"},
    "dash.action_req": {"de": "Aktion erforderlich","en": "Action required"},
    "dash.nothing_open":{"de": "Nichts offen",      "en": "Nothing open"},
    "dash.approved":   {"de": "Genehmigt",          "en": "Approved"},
    "dash.exported":   {"de": "Exportiert",         "en": "Exported"},
    "dash.recent":     {"de": "Letzte Rechnungen",  "en": "Recent Invoices"},
    "dash.view_all":   {"de": "Alle anzeigen",      "en": "View all"},
    "dash.quick_actions": {"de": "Schnellaktionen", "en": "Quick Actions"},
    "dash.upload_btn": {"de": "Rechnung hochladen", "en": "Upload Invoice"},
    "dash.approval_queue": {"de": "Genehmigungswarteschlange", "en": "Approval Queue"},
    "dash.sepa_export":{"de": "SEPA Export",        "en": "SEPA Export"},
    "dash.all_statuses":{"de": "Alle Status",       "en": "All Statuses"},
    "dash.rejected":   {"de": "Abgelehnt",          "en": "Rejected"},
    "dash.duplicates": {"de": "Duplikate",          "en": "Duplicates"},
    "dash.sepa_csv":   {"de": "SEPA / D365 / CSV",  "en": "SEPA / D365 / CSV"},

    # Invoice list
    "list.title":      {"de": "Rechnungen",         "en": "Invoices"},
    "list.total":      {"de": "Rechnungen gesamt",  "en": "invoices total"},
    "list.upload":     {"de": "+ Hochladen",        "en": "+ Upload"},
    "list.search":     {"de": "Lieferant, Rechnungsnummer oder Dateiname suchen…", "en": "Search by vendor, invoice number or filename…"},
    "list.all":        {"de": "Alle",               "en": "All"},
    "list.vendor":     {"de": "Lieferant",          "en": "Vendor"},
    "list.inv_nr":     {"de": "Rechnungsnr.",       "en": "Invoice No."},
    "list.date":       {"de": "Datum",              "en": "Date"},
    "list.amount":     {"de": "Betrag",             "en": "Amount"},
    "list.status":     {"de": "Status",             "en": "Status"},
    "list.source":     {"de": "Quelle",             "en": "Source"},
    "list.empty":      {"de": "Keine Rechnungen gefunden", "en": "No invoices found"},
    "list.adjust":     {"de": "Filter anpassen oder neue Rechnung hochladen", "en": "Adjust filters or upload a new invoice"},
    "list.source_gmail": {"de": "✉ Gmail",          "en": "✉ Gmail"},
    "list.source_upload": {"de": "↑ Upload",        "en": "↑ Upload"},

    # Status labels
    "status.extracted": {"de": "Extrahiert",        "en": "Extracted"},
    "status.validated": {"de": "Genehmigt",         "en": "Approved"},
    "status.rejected":  {"de": "Abgelehnt",         "en": "Rejected"},
    "status.exported":  {"de": "Exportiert",        "en": "Exported"},
    "status.error":     {"de": "Fehler",             "en": "Error"},

    # Invoice detail
    "detail.back":     {"de": "Zurück",             "en": "Back"},
    "detail.approve":  {"de": "Genehmigen",         "en": "Approve"},
    "detail.reject":   {"de": "Ablehnen",           "en": "Reject"},
    "detail.reject_reason": {"de": "Ablehnungsgrund eingeben:", "en": "Enter rejection reason:"},
    "detail.reject_placeholder": {"de": "Z.B. Doppelte Rechnung, fehlerhafter Betrag…", "en": "E.g. duplicate invoice, incorrect amount…"},
    "detail.reject_confirm": {"de": "Ablehnen bestätigen", "en": "Confirm rejection"},
    "detail.cancel":   {"de": "Abbrechen",          "en": "Cancel"},
    "detail.inv_data": {"de": "Rechnungsdaten",     "en": "Invoice Data"},
    "detail.line_items": {"de": "Positionen",       "en": "Line Items"},
    "detail.ai_conf":  {"de": "KI-Konfidenz",       "en": "AI Confidence"},
    "detail.vendor":   {"de": "Lieferant",          "en": "Vendor"},
    "detail.address":  {"de": "Adresse",            "en": "Address"},
    "detail.vat_nr":   {"de": "USt-IdNr.",          "en": "VAT Number"},
    "detail.inv_nr":   {"de": "Rechnungsnummer",    "en": "Invoice Number"},
    "detail.inv_date": {"de": "Rechnungsdatum",     "en": "Invoice Date"},
    "detail.due_date": {"de": "Fälligkeitsdatum",   "en": "Due Date"},
    "detail.iban":     {"de": "IBAN",               "en": "IBAN"},
    "detail.reference":{"de": "Verwendungszweck",   "en": "Payment Reference"},
    "detail.currency": {"de": "Währung",            "en": "Currency"},
    "detail.net":      {"de": "Netto",              "en": "Net"},
    "detail.vat":      {"de": "MwSt.",              "en": "VAT"},
    "detail.gross":    {"de": "Brutto",             "en": "Gross"},
    "detail.metadata": {"de": "Metadaten",          "en": "Metadata"},
    "detail.source":   {"de": "Quelle",             "en": "Source"},
    "detail.created":  {"de": "Erstellt",           "en": "Created"},
    "detail.approved_by": {"de": "Genehmigt von",   "en": "Approved by"},
    "detail.approved_at": {"de": "Genehmigt am",    "en": "Approved on"},
    "detail.d365_id":  {"de": "D365 ID",            "en": "D365 ID"},
    "detail.pdf_preview": {"de": "PDF-Vorschau",    "en": "PDF Preview"},
    "detail.open_tab": {"de": "In neuem Tab öffnen","en": "Open in new tab"},
    "detail.extraction_pending": {"de": "KI-Extraktion ausstehend", "en": "AI Extraction Pending"},
    "detail.extraction_running": {"de": "Die Daten werden im Hintergrund extrahiert", "en": "Data is being extracted in the background"},
    "detail.rejected_label": {"de": "Abgelehnt",   "en": "Rejected"},
    "detail.no_items": {"de": "Keine Positionen extrahiert", "en": "No line items extracted"},
    "detail.description": {"de": "Beschreibung",   "en": "Description"},
    "detail.quantity": {"de": "Menge",             "en": "Qty"},
    "detail.unit_price": {"de": "Einzelpreis",     "en": "Unit Price"},
    "detail.vat_rate": {"de": "MwSt.",             "en": "VAT"},
    "detail.total":    {"de": "Gesamt",            "en": "Total"},
    "detail.approved_toast": {"de": "Rechnung genehmigt ✓", "en": "Invoice approved ✓"},
    "detail.rejected_toast": {"de": "Rechnung abgelehnt",   "en": "Invoice rejected"},
    "detail.not_found": {"de": "Rechnung nicht gefunden",    "en": "Invoice not found"},
    "detail.source_gmail": {"de": "✉ Gmail",       "en": "✉ Gmail"},
    "detail.source_upload": {"de": "↑ Manueller Upload", "en": "↑ Manual Upload"},
    "detail.no_inv_nr": {"de": "Keine Rechnungsnr.", "en": "No invoice number"},
    "detail.uploaded": {"de": "Hochgeladen",        "en": "Uploaded"},
    "detail.download_pdf": {"de": "PDF",            "en": "PDF"},
    "detail.not_present": {"de": "Nicht vorhanden", "en": "Not present"},
    "detail.r2_note":  {"de": "(Öffnet S3-PDF nach API-Setup)", "en": "(Opens S3 PDF after API setup)"},
    "detail.copy":     {"de": "Kopieren",           "en": "Copy"},

    # Upload
    "upload.title":    {"de": "Rechnung hochladen", "en": "Upload Invoice"},
    "upload.subtitle": {"de": "PDF-Dateien per Drag & Drop oder Klick hochladen", "en": "Upload PDF files via drag & drop or click"},
    "upload.drop":     {"de": "PDF hier ablegen",   "en": "Drop PDF here"},
    "upload.releasing":{"de": "Loslassen zum Hochladen", "en": "Release to upload"},
    "upload.click":    {"de": "oder klicken zum Auswählen · max. 20 MB pro Datei", "en": "or click to select · max. 20 MB per file"},
    "upload.files":    {"de": "Datei",              "en": "file"},
    "upload.files_pl": {"de": "Dateien",            "en": "files"},
    "upload.done":     {"de": "abgeschlossen",      "en": "completed"},
    "upload.all_btn":  {"de": "Alle hochladen",     "en": "Upload all"},
    "upload.ready":    {"de": "Bereit",             "en": "Ready"},
    "upload.uploading":{"de": "Wird hochgeladen…",  "en": "Uploading…"},
    "upload.extracting":{"de": "KI-Extraktion läuft…", "en": "AI extraction running…"},
    "upload.complete": {"de": "Abgeschlossen",      "en": "Complete"},
    "upload.error":    {"de": "Fehler",             "en": "Error"},
    "upload.view":     {"de": "Ansehen",            "en": "View"},
    "upload.what_happens": {"de": "Was passiert nach dem Upload?", "en": "What happens after upload?"},
    "upload.step1":    {"de": "PDF wird sicher in Cloudflare R2 gespeichert", "en": "PDF is securely stored in Cloudflare R2"},
    "upload.step2":    {"de": "Claude KI extrahiert Rechnungsdaten (Lieferant, Betrag, IBAN…)", "en": "Claude AI extracts invoice data (vendor, amount, IBAN…)"},
    "upload.step3":    {"de": "Automatische Validierung und Duplikatsprüfung", "en": "Automatic validation and duplicate check"},
    "upload.step4":    {"de": "Rechnung erscheint in der Genehmigungswarteschlange", "en": "Invoice appears in the approval queue"},
    "upload.success":  {"de": "Rechnung hochgeladen. KI-Extraktion läuft im Hintergrund.", "en": "Invoice uploaded. AI extraction running in background."},
    "upload.view_details": {"de": "Details ansehen →", "en": "View details →"},

    # Export
    "export.title":    {"de": "Export",             "en": "Export"},
    "export.subtitle": {"de": "Genehmigte Rechnungen exportieren oder an Dynamics 365 übermitteln", "en": "Export approved invoices or push to Dynamics 365"},
    "export.format":   {"de": "Exportformat",       "en": "Export Format"},
    "export.sepa_desc":{"de": "pain.001.001.03 Standard", "en": "pain.001.001.03 Standard"},
    "export.csv_desc": {"de": "Für Bankimport",     "en": "For bank import"},
    "export.d365_desc":{"de": "Direkt-Push (Phase 3)", "en": "Direct push (Phase 3)"},
    "export.phase3":   {"de": "Phase 3",            "en": "Phase 3"},
    "export.approved": {"de": "genehmigte Rechnung","en": "approved invoice"},
    "export.approved_pl": {"de": "genehmigte Rechnungen", "en": "approved invoices"},
    "export.selected": {"de": "ausgewählt",         "en": "selected"},
    "export.btn":      {"de": "Exportieren",        "en": "Export"},
    "export.exporting":{"de": "Exportieren…",       "en": "Exporting…"},
    "export.empty":    {"de": "Keine genehmigten Rechnungen", "en": "No approved invoices"},
    "export.empty_sub":{"de": "Rechnungen müssen zuerst genehmigt werden", "en": "Invoices must be approved first"},
    "export.go_queue": {"de": "Zur Genehmigungswarteschlange", "en": "Go to approval queue"},
    "export.total_sel":{"de": "Rechnungen ausgewählt", "en": "invoices selected"},
    "export.total":    {"de": "Gesamt",             "en": "Total"},
    "export.no_iban":  {"de": "Keine IBAN",         "en": "No IBAN"},
    "export.done":     {"de": "Rechnungen exportiert ✓", "en": "invoices exported ✓"},

    # Dev banner
    "dev.label":       {"de": "Dev Mode",           "en": "Dev Mode"},
    "dev.switch_role": {"de": "Rolle wechseln",     "en": "Switch role"},
    "dev.logout":      {"de": "Abmelden",           "en": "Log out"},

    # Common
    "common.details":  {"de": "Details",            "en": "Details"},
    "common.none":     {"de": "—",                  "en": "—"},
    "common.close":    {"de": "Schließen",          "en": "Close"},
}


def get_translator(lang: str):
    """Return a translation function for the given language."""
    lang = lang if lang in ("de", "en") else "de"

    def t(key: str, **kwargs: str) -> str:
        entry = TRANSLATIONS.get(key)
        if entry is None:
            return key
        text = entry.get(lang, entry.get("de", key))
        for k, v in kwargs.items():
            text = text.replace(f"{{{k}}}", v)
        return text

    return t
