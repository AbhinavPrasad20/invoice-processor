# Invoice Processor — Build Plan

> **Process:** Plan → Approve → Build → Review → Improve
> Each phase requires your approval before implementation begins.
> Every session ends with an update to `improvement.md`.

---

## What We're Building

An internal invoice processing web application for a German company.

| Capability | Detail |
|---|---|
| Ingestion | Gmail polling + drag-and-drop PDF upload |
| AI Extraction | Claude (claude-sonnet-4-6) — one call per invoice |
| Validation | Amounts, VAT numbers, IBAN format, duplicate detection |
| Approval | Human review queue with approve/reject workflow |
| Export | SEPA XML (pain.001), Bank CSV, Dynamics 365 push |
| UI | Jinja2 + HTMX, German primary / English secondary |
| Volume | < 100 PDFs/day — no over-engineering |

---

## Phase Overview

```
Phase 1 — Foundation (NOW)      ████████████████ COMPLETE
Phase 2 — Core Pipeline         ░░░░░░░░░░░░░░░░ NEXT
Phase 3 — Integrations          ░░░░░░░░░░░░░░░░ PENDING
Phase 4 — Auth & Production     ░░░░░░░░░░░░░░░░ PENDING
Phase 5 — Polish & Hardening    ░░░░░░░░░░░░░░░░ PENDING
```

---

## Phase 1 — Foundation ✅ COMPLETE

**Goal:** Runnable skeleton with all structure in place. No external service calls needed to start.

### What was built
- [x] Full directory structure (`app/`, `tests/`, `migrations/`, `.cursor/rules/`)
- [x] `app/config.py` — Pydantic Settings, all env vars documented
- [x] `app/database.py` — Supabase client (lazy init)
- [x] `app/storage.py` — Cloudflare R2 client (upload, presigned URL, delete)
- [x] `app/models/invoice.py` — Full Pydantic v2 models (Decimal everywhere)
- [x] `app/models/user.py` — User and token models
- [x] `app/services/ai_extractor.py` — Claude extraction (one call per PDF)
- [x] `app/services/validator.py` — Amount, IBAN, VAT validation
- [x] `app/services/duplicate_checker.py` — Local + D365 duplicate detection
- [x] `app/services/sepa_exporter.py` — SEPA XML + Bank CSV generation
- [x] `app/routers/invoices.py` — CRUD + approve/reject (HTMX)
- [x] `app/routers/upload.py` — PDF upload + background extraction
- [x] `app/routers/export.py` — SEPA/CSV export endpoints
- [x] `app/main.py` — FastAPI app factory
- [x] Templates: `base.html`, `invoice_list.html`, `invoice_detail.html`, `upload.html`
- [x] `migrations/001_initial_schema.sql` — Supabase schema + RLS policies
- [x] `tests/unit/test_validator.py` — Validator unit tests
- [x] `tests/unit/test_sepa_exporter.py` — SEPA/CSV unit tests
- [x] `.cursor/rules/` — 4 Cursor rules (project, Python, security, FastAPI)
- [x] `.env.example` — All env vars documented
- [x] `improvement.md` — Self-learning file seeded with all ADRs and gotchas
- [x] `requirements.txt` — All dependencies pinned

### To activate Phase 1
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
brew install poppler libmagic   # system deps for PDF processing
cp .env.example .env            # fill in your credentials
# Run the Supabase migration in your Supabase SQL editor
uvicorn app.main:app --reload
```

---

## Phase 2 — Core Pipeline (NEXT — awaiting approval)

**Goal:** End-to-end working invoice flow. Upload a PDF → see extracted data → approve it.

### Tasks
- [ ] **2.1** Wire up Supabase: run migration, test real DB insert/read
- [ ] **2.2** Wire up Cloudflare R2: test real file upload and presigned URL
- [ ] **2.3** Test AI extraction end-to-end with a real sample invoice PDF
- [ ] **2.4** Build approval queue UI (`/invoices?status=extracted`)
- [ ] **2.5** Add inline PDF viewer in `invoice_detail.html` (presigned R2 URL in `<iframe>`)
- [ ] **2.6** HTMX approve/reject workflow — full round-trip test
- [ ] **2.7** `tests/integration/test_upload_flow.py` — mock Supabase + R2, real extractor mock
- [ ] **2.8** `app/services/gmail_poller.py` — Gmail OAuth flow + attachment extraction
- [ ] **2.9** APScheduler setup in `main.py` lifespan for Gmail polling
- [ ] **2.10** i18n: `python-i18n` setup, DE strings for all templates

**API cost impact:** Phase 2 requires real Claude API calls. Each test invoice = ~1 API call.
Use the sample invoice in `docs/sample_invoice.pdf` for testing. Budget: ~$0.50–$2 total.

**Approval gate:** Demo the approve/reject loop on 2 real invoices before proceeding.

---

## Phase 3 — Integrations (pending Phase 2 approval)

**Goal:** Connect to Dynamics 365 and complete the export loop.

### Tasks
- [ ] **3.1** `app/services/dynamics365.py` — D365 OData client with token caching
- [ ] **3.2** D365 duplicate check in `duplicate_checker.py` (replace TODO stub)
- [ ] **3.3** D365 invoice push endpoint (`/export/d365`)
- [ ] **3.4** SEPA XML export UI — select validated invoices → download XML
- [ ] **3.5** Bank CSV export UI
- [ ] **3.6** Export history tracking (update invoice status to `exported` + timestamp)
- [ ] **3.7** `tests/integration/test_dynamics365.py` — mock D365 OAuth + OData

**Approval gate:** Export a real SEPA XML, validate against pain.001.001.03 XSD.

---

## Phase 4 — Auth & Production Hardening (pending Phase 3 approval)

**Goal:** Real authentication, role-based access, production deployment.

### Tasks
- [ ] **4.1** `app/routers/auth.py` — Supabase Auth integration (email/password)
- [ ] **4.2** JWT middleware — protect all routes
- [ ] **4.3** Role enforcement: VIEWER (read-only), APPROVER (can approve), ADMIN (all)
- [ ] **4.4** Audit log: `approver_id` + `approved_at` columns (migration 002)
- [ ] **4.5** Gmail processed_emails idempotency table (migration 003)
- [ ] **4.6** Rate limiting on upload endpoint (max N PDFs/hour per user)
- [ ] **4.7** `Dockerfile` + `docker-compose.yml`
- [ ] **4.8** GitHub Actions CI: lint (ruff), type check (mypy), pytest
- [ ] **4.9** Environment-specific configs (staging vs production)
- [ ] **4.10** Health check endpoint with DB + R2 + Anthropic connectivity check

**Approval gate:** Full auth flow working. CI green. Deploy to staging.

---

## Phase 5 — Polish & Continuous Improvement (pending Phase 4 approval)

**Goal:** Smooth internal UX, observability, and ongoing improvement loop.

### Tasks
- [ ] **5.1** DE/EN language switcher in nav (persistent per-user preference)
- [ ] **5.2** Extraction confidence UI — highlight low-confidence fields in yellow
- [ ] **5.3** Bulk export: select multiple validated invoices → export all
- [ ] **5.4** Dashboard: invoice counts by status, daily volume chart
- [ ] **5.5** Email notifications: alert approvers when new invoices arrive
- [ ] **5.6** Error reporting: structured error logs to Supabase `error_logs` table
- [ ] **5.7** `/api/webhooks/gmail` — push-based Gmail notifications (replace polling)
- [ ] **5.8** OWASP security audit on all endpoints
- [ ] **5.9** Load test with 100 concurrent uploads

---

## Cost Budget

| Service | Usage Estimate | Monthly Cost |
|---|---|---|
| Anthropic Claude | 100 PDFs/day × 30 days = 3,000 calls | ~$15–$30 |
| Supabase | Free tier (< 500MB) | $0 |
| Cloudflare R2 | 3,000 PDFs × 1MB avg = 3GB | ~$0.05 |
| Hosting (Fly.io/Railway) | 512MB instance | ~$5–$10 |
| **Total** | | **~$20–$40/month** |

---

## Decision Log

| # | Decision | Made By | Date |
|---|---|---|---|
| 1 | FastAPI over Django | Spec | 2026-05-03 |
| 2 | HTMX over React | Spec | 2026-05-03 |
| 3 | Supabase over raw Postgres | Spec | 2026-05-03 |
| 4 | Claude over GPT-4 for extraction | Spec | 2026-05-03 |
| 5 | Start with Phase 2 before D365 | Plan | 2026-05-03 |

---

## How We Work Together

1. **You approve each phase** before implementation starts
2. **I flag decisions** that need your input before writing code
3. **Every session ends** with `improvement.md` updated
4. **No surprises**: if a task turns out bigger than expected, I stop and tell you
5. **Cost-conscious**: I tell you when an action will make real API calls
