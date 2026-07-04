# improvement.md — Self-Learning & Continuous Improvement Log

> **How to use this file:**
> Every time a bug is found, a pattern is established, a decision is made, or a mistake is avoided —
> log it here. Before starting any new feature, read the relevant sections.
> This file is the project's memory. Keep it up to date every session.

---

## Architecture Decisions (ADRs)

### ADR-001 — Decimal over float for all money
**Date:** 2026-05-03
**Decision:** All monetary values use `decimal.Decimal`, never `float`.
**Why:** Float arithmetic introduces rounding errors in financial calculations.
`0.1 + 0.2 != 0.3` in float. SEPA and D365 both require exact values.
**Rule:** Import `Decimal` at module level. Store as `NUMERIC(15,4)` in Postgres.

### ADR-002 — Claude called once per invoice
**Date:** 2026-05-03
**Decision:** A single Anthropic API call per invoice PDF. No retry-with-new-prompt loops.
**Why:** Keeps costs O(n) with invoice count, not O(n²). Failures surface for human review.
**Rule:** `AIExtractor.extract()` raises `ExtractionError` on failure. Caller updates DB status.

### ADR-003 — No Celery, No Redis
**Date:** 2026-05-03
**Decision:** FastAPI `BackgroundTasks` + `APScheduler` for all async work.
**Why:** Under 100 PDFs/day. Celery adds significant ops overhead for this volume.
**Limit:** If volume exceeds 500/day or tasks need retries/priorities, revisit.

### ADR-004 — Supabase RLS as the primary auth layer
**Date:** 2026-05-03
**Decision:** Row Level Security policies on all tables. Service role key only on server.
**Why:** Defence-in-depth. Even if a bug bypasses app-level auth, DB policies hold.

### ADR-005 — MIME validation with python-magic, not file extensions
**Date:** 2026-05-03
**Decision:** File type validated by reading file header bytes, not `.pdf` extension.
**Why:** Trivial to rename a `.exe` to `.pdf`. Magic bytes cannot be faked.

---

## Known Pitfalls & Gotchas

### P-001 — Supabase JSONB and Decimal serialisation
**Symptom:** `Decimal` values fail JSON serialisation when calling `.model_dump()` for Supabase insert.
**Fix:** Always use `.model_dump(mode="json")` which converts Decimal → string.
Supabase stores as text in JSONB; cast back to `Decimal` when reading.

### P-002 — APScheduler timezone-aware jobs
**Symptom:** Gmail polling fires at wrong times when server is not in UTC.
**Fix:** Always pass `timezone="UTC"` when creating APScheduler jobs. Convert to local time in the UI only.

### P-003 — pdf2image requires poppler system dependency
**Symptom:** `pdf2image` fails with `PDFInfoNotInstalledError` on fresh deploy.
**Fix:** Install poppler: `brew install poppler` (macOS) / `apt-get install poppler-utils` (Linux).
Add to Dockerfile/deploy docs.

### P-004 — Supabase client is synchronous
**Symptom:** Calling `supabase-py` in an `async def` blocks the event loop.
**Fix:** Wrap sync Supabase calls in `asyncio.to_thread(...)` when called from async context.
Or batch DB operations before/after async boundaries.

### P-005 — D365 OAuth token caching
**Symptom:** D365 service generates a new OAuth token on every request — hitting rate limits.
**Fix:** Cache the token with expiry. Use `functools.lru_cache` with TTL or store in app state.

---

## Security Learnings

### S-001 — Never log extracted_data in full
**Date:** 2026-05-03
**Issue:** Logging `extracted_data` can expose IBAN, VAT numbers in log files.
**Rule:** Log only `invoice_id` and `status` in service logs. Never log financial payloads.

### S-002 — SEPA XML debtor details must come from config, not user input
**Issue:** If the debtor IBAN/BIC came from user input, an attacker could redirect payments.
**Rule:** Debtor details (payer) always come from `settings` / config. Only payee details come from invoice.

---

## Performance Notes

### PERF-001 — Limit Claude to 10 PDF pages
**Date:** 2026-05-03
**Note:** `pdf2image` converts all pages. Capped at 10 pages max.
Most invoices are 1-3 pages. This prevents token explosion on scanned multi-page documents.

### PERF-002 — R2 presigned URLs expire in 1 hour
**Note:** Presigned URL TTL is 3600s. Sufficient for review sessions.
If users share links, they will expire. Do not cache or bookmark presigned URLs.

---

## Testing Patterns

### T-001 — Mock external services at the settings level
**Pattern:** Patch `app.config.get_settings` in `conftest.py` to avoid real API calls in unit tests.
Never make real Anthropic, Supabase, or R2 calls in unit tests.

### T-002 — Test validator edge cases exhaustively
**Pattern:** The validator is the core business logic. Target 100% branch coverage on `validator.py`.

### T-003 — SEPA XML — validate with lxml schema, not just parse
**TODO:** Add pain.001.001.03 XSD validation to `test_sepa_exporter.py` once XSD is sourced.

---

## Process Improvements

### PR-001 — Approval workflow needs audit log
**Date:** 2026-05-03
**Observation:** Current approve/reject routes update status but don't log who approved and when.
**TODO:** Add `approver_id` and `approved_at` columns to invoices table in a future migration.

### PR-002 — Gmail polling needs idempotency key
**Date:** 2026-05-03
**Observation:** If the Gmail poller crashes mid-run, it may re-process emails.
**TODO:** Store Gmail `message_id` in a processed_emails table. Check before processing.

---

## Dependencies to Watch

| Package | Current Risk | Notes |
|---|---|---|
| `supabase-py` | API changes often | Pin minor version, review on upgrade |
| `anthropic` | Model names change | `ANTHROPIC_MODEL` is configurable via env |
| `pdf2image` | Poppler dep | System dependency — document in deploy guide |
| `python-magic` | libmagic on macOS | `brew install libmagic` needed on dev machines |

---

---

## UI / Frontend Learnings

### UI-001 — Tailwind @apply cannot use variant+custom-color combos
**Date:** 2026-05-03
**Issue:** `@apply hover:border-brand-400` in a CSS component layer fails in Tailwind v3.
Custom theme-extension colors work with direct `@apply` but NOT with variant prefixes.
**Fix:** Use plain CSS property values (`border-color: #60a5fa`) for hover/active states on custom colors.
**Rule:** In `index.css`, never use `hover:`, `focus:`, `active:` with custom theme extension colors in `@apply`.

### UI-002 — React namespace not available with react-jsx transform
**Date:** 2026-05-03
**Issue:** With `"jsx": "react-jsx"` in tsconfig, `React.ElementType`, `React.ReactNode`,
`React.Dispatch` fail at compile time — React namespace isn't auto-imported.
**Fix:** Import specific types: `import { type ElementType, type ReactNode, type Dispatch } from 'react'`
**Rule:** Never use `React.X` type references — always import the specific type.

### UI-003 — `animate-in` class doesn't exist in core Tailwind v3
**Date:** 2026-05-03
**Issue:** Used `animate-in` CSS class for toast animations — it's from `tailwindcss-animate` plugin,
not core Tailwind. Class is silently ignored by the browser.
**Fix:** Use `transition-opacity duration-200` or add the plugin explicitly.
**Rule:** Only use Tailwind classes from core + explicitly listed plugins. Unknown classes fail silently.

### UI-004 — Auth bypass dev banner approach
**Date:** 2026-05-03
**Pattern:** Bottom fixed banner with role switcher. `isDevMode` flag in AuthContext.
Only appears in dev, zero impact on production flow. Role switcher enables full coverage of all
RBAC-gated UI without needing multiple real accounts.

---

---

## Phase 2 — Pipeline Integration Learnings

### P2-001 — Config must be fully Optional for dev safety
**Date:** 2026-05-04
**Issue:** `pydantic_settings.BaseSettings` with required fields crashes on import if `.env` is absent.
Every external API key (Claude, Gmail, Supabase, R2, D365) must have a `None` default.
**Pattern:** Add `has_X` properties (`has_anthropic`, `has_gmail`, etc.) so every service can
check before attempting an API call, instead of relying on try/except.
**Rule:** The app must always start in mock mode. Real integrations are opt-in via `.env`.

### P2-002 — Pipeline must store "pending" first, then update
**Date:** 2026-05-04
**Pattern:** Create the invoice record as `status=pending` before extraction starts. This means the
UI shows the invoice immediately (with a spinner) and there is no window where a restart can lose it.
If extraction fails, the record stays as `status=error` and is recoverable.
**Rule:** Never write to storage only on success. Write optimistically, update on result.

### P2-003 — Claude extraction: single call per PDF, no retries
**Date:** 2026-05-04
**Design:** One `messages.create` call per invoice. If it fails, the invoice goes to `error` status
and a human reviews it. We never retry automatically — retry amplifies cost on flaky inputs.
**Cost control:** PDF pages capped at 10. DPI=150 keeps image size manageable (~200KB/page).
Mock fallback activates automatically when `ANTHROPIC_API_KEY` is absent.

### P2-004 — D365FO requires TWO separate CSV files (headers + lines)
**Date:** 2026-05-04
**Issue:** D365 Finance & Operations Data Management Framework (DMF) imports header and line entities
separately via `VendorInvoiceHeaderEntity` and `VendorInvoiceLinesEntity`.
A single flat CSV won't work for multi-line invoices.
**Fix:** Generate both files and ZIP them for one-click download.
**Import path in D365FO:** Workspaces → Data Management → Import → select entity → upload CSV.
**Rule:** Always produce both files in the same export batch. HEADERREFERENCE links them.

### P2-005 — Duplicate check must exclude self and rejected invoices
**Date:** 2026-05-04
**Issue:** When an invoice is first inserted (status=pending), checking duplicates without excluding
itself causes it to immediately flag itself. Also, a previously rejected invoice should not block
a legitimate re-submission.
**Fix:** `_check_duplicate_in_store(exclude_id=inv_id)` + skip `rejected`/`duplicate` statuses.
**Rule:** Duplicate check = vendor_name + invoice_number match, excluding self and rejected.

### P2-006 — Gmail OAuth2 setup is a one-time interactive step
**Date:** 2026-05-04
**Pattern:** Run `python -m app.services.gmail_service setup` once per environment to do the OAuth
browser consent. Token is saved to `secrets/gmail_token.json` and auto-refreshed thereafter.
**Security:** `secrets/` is in `.gitignore`. Never commit OAuth tokens or credentials JSON.
**Labels used:** `Invoice/Processed` and `Invoice/Error` — avoids re-processing and makes
failures visible directly in Gmail.

### P2-007 — Mock extraction uniqueness needs microseconds not seconds
**Date:** 2026-05-04
**Issue:** `datetime.now().strftime('%Y%m%d%H%M%S')` produces the same string within the same
second. Tests that call `_mock_extract()` twice in a loop always got identical invoice numbers.
**Fix:** Use `%Y%m%d%H%M%S%f` (microseconds). Now unique within the same millisecond.
**Rule:** Any ID or reference generated from timestamp must include sub-second resolution.

### P2-008 — Validation layer collects all issues, never short-circuits
**Date:** 2026-05-04
**Pattern:** `validate_extracted()` runs all checks and returns a `ValidationResult` with a list
of warnings. The invoice enters the approval queue regardless of warnings — humans make the final
call. Hard errors (missing vendor name, invalid IBAN) are surfaced prominently; soft warnings
(missing VAT number) are shown but don't block the flow.
**Rule:** Validation warns, humans decide. Only true duplicates are auto-rejected.

---

## Test Coverage — Phase 2

| Test file | Tests | Coverage |
|---|---|---|
| `test_validator.py` | 16 | All validation rules, bilingual messages, serialisation |
| `test_ai_extractor.py` | 8 | Normaliser, mock fallback, unique IDs, monkeypatching |
| `test_d365_exporter.py` | 15 | Headers CSV, lines CSV, bundle ZIP, edge cases |
| `test_pipeline.py` | 12 | Full pipeline E2E, duplicate detection, store mutations |
| `test_sepa_exporter.py` | 5 | SEPA XML validity, bank CSV structure |
| **Total** | **59** | **59/59 passed** |

---

*Last updated: 2026-06-01 — Phase 2 pipeline (Gmail + Claude + Validation + D365FO)*

---

## Phase 3 — S3, D365 OData Duplicate Check, No Pending Status

### Architecture decisions logged

**AWS S3 for all PDFs (Gmail + Manual Upload):**
- Both ingestion paths call `storage.upload_pdf(bytes, filename)` before the pipeline starts.
- Returns `s3://bucket/key` URL (or `mock://` if not configured).
- Pre-signed URL generated on demand via `GET /invoices/{id}/pdf-url` (15 min TTL).
- PDF bytes are passed to Claude then discarded — only the URL is persisted.

**D365FO OData Duplicate Check → Warning only:**
- Query: `VendorInvoiceHeadersV2?$filter=InvoiceNumber eq '...'&$count=true`
- Auth: Azure AD client credentials (app-to-app). Token cached in-process for `expires_in - 60s`.
- On match: add warning with severity `duplicate` (🟠). Invoice stays `extracted`.
- On D365 unavailable: add warning with severity `info` (🔵). Never blocks.
- In-memory same-batch dedup also checked (catches two emails with same invoice in same 6h run).
- **Rule learned:** Duplicate = human decision. Automation warns, never rejects.

**No "pending" status:**
- Removed from mock data, UI filter tabs, badge CSS, i18n, stats.
- New statuses: `extracted | validated | rejected | exported | error`.
- `error` status is set when Claude extraction fails completely (corrupt PDF, API timeout).

**Gmail poll interval → 6 hours:**
- `settings.gmail_poll_interval_hours = 6` replaces the old minutes config.
- APScheduler `IntervalTrigger(hours=...)` used.

**Removed:**
- `app/database.py` (Supabase client — no database used)
- `migrations/` (SQL schema — no database used)
- `app/services/d365_exporter.py` DMF ZIP export removed from UI (SEPA XML + Bank CSV only)
- `/mock-export-d365` endpoint removed
- `/mock-export` endpoint renamed to `/export/sepa` (POST)
- `/mock-upload` (JSON body) replaced by `/upload-pdf` (real multipart FormData)

**Real file upload endpoint (`POST /upload-pdf`):**
- Accepts `multipart/form-data` with a `file` field.
- Size limit: `MAX_PDF_SIZE_MB` (default 20 MB).
- UI polls `GET /invoices/{id}/status` after upload to show live progress.
- Pipeline runs in `asyncio.to_thread()` — does not block the event loop.

**Export endpoint (`POST /export/sepa`):**
- Accepts JSON `{ invoice_ids: [...], format: "sepa"|"csv" }`.
- Returns SEPA XML or Bank CSV as a file download attachment.
- Marks invoices as `exported` after download.

### Potential issues to watch
1. **In-memory store lost on restart** — all invoices disappear. Production needs PostgreSQL or Redis.
2. **D365 token caching is per-process** — horizontal scaling requires a shared cache (Redis).
3. **Claude API latency** — P99 ~30s for multi-page PDFs. Upload endpoint will time out at ~60s for very large files.
4. **S3 pre-signed URL TTL** — 15 min is tight for batch review; consider raising to 30–60 min.
5. **Gmail label race condition** — if the poller crashes after download but before labelling, PDF is re-processed. Added "Invoice/Processing" label before download in design (not yet implemented — track as tech debt).

---

## Test Coverage — Phase 3

| Test file | Tests | Notes |
|---|---|---|
| `test_pipeline.py` | 10 | Updated for new signature (pdf_url), no rejection on dup, error status |
| `test_validator.py` | 16 | Unchanged |
| `test_ai_extractor.py` | 8 | Unchanged |
| `test_d365_exporter.py` | 15 | D365FO CSV generation logic retained even though UI export removed |
| `test_sepa_exporter.py` | 5 | Unchanged |

---

*Last updated: 2026-06-01 — Phase 3 (S3 storage, D365 OData dup check, no pending status)*
*Next review: After Phase 4 (PostgreSQL persistence for production)*
