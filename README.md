# Invoice Processor

Internal invoice processing system. Receives PDF invoices, extracts structured data via Claude AI, validates, and exports as SEPA XML or pushes to Dynamics 365.

## Quick Start

```bash
# 1. System dependencies (macOS)
brew install poppler libmagic

# 2. Python environment
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Environment
cp .env.example .env
# Edit .env with your credentials

# 4. Database
# Run migrations/001_initial_schema.sql in your Supabase SQL Editor

# 5. Run
uvicorn app.main:app --reload
# → http://localhost:8000
```

## Tech Stack

| Layer | Technology |
|---|---|
| Web | FastAPI + Jinja2 + HTMX |
| Database | Supabase (PostgreSQL) |
| File Storage | Cloudflare R2 |
| AI Extraction | Anthropic Claude (claude-sonnet-4-6) |
| Background Tasks | FastAPI BackgroundTasks + APScheduler |
| Money | `decimal.Decimal` — never float |

## Project Structure

```
app/
  main.py           FastAPI app factory
  config.py         Settings (Pydantic, .env)
  database.py       Supabase client
  storage.py        Cloudflare R2 client
  models/           Pydantic data models
  routers/          FastAPI route handlers
  services/         Business logic
  templates/        Jinja2 HTML templates
  static/           CSS/JS assets
migrations/         SQL migration files
tests/              pytest test suite
improvement.md      Self-learning log — READ BEFORE CODING
PLAN.md             Phased build plan
```

## Running Tests

```bash
pytest tests/unit/ -v
```

## Build Plan

See [PLAN.md](PLAN.md) for the full phased roadmap with approval gates.

## Improvement Log

See [improvement.md](improvement.md) for architecture decisions, known pitfalls, and lessons learned.
Always read this before starting a new feature.
