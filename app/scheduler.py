"""
Background job scheduler.

Jobs:
  gmail_poll — runs every 6 hours (configurable via GMAIL_POLL_INTERVAL_HOURS)
               Downloads PDF attachments from Gmail, uploads to S3, runs pipeline.

APScheduler with in-memory job store — no Redis needed.
Starts with the FastAPI lifespan, stops on shutdown.
"""
from __future__ import annotations
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def _gmail_poll_job() -> None:
    """
    Pull new invoice PDFs from Gmail, upload each to S3, run pipeline.
    Runs on a fixed interval (default 6 hours).
    """
    from app.config import get_settings
    from app.services.gmail_service import poll_inbox
    from app.storage import upload_pdf
    from app.services.pipeline import process_pdf, PipelineError

    settings = get_settings()
    if not settings.has_gmail:
        logger.info("Gmail not configured — skipping poll")
        return

    logger.info("Gmail poll job starting…")
    try:
        attachments = poll_inbox()
    except Exception as exc:
        logger.error("Gmail poll failed: %s", exc, exc_info=True)
        return

    logger.info("Gmail poll: %d new PDF attachment(s) found", len(attachments))

    for att in attachments:
        try:
            # Upload PDF to S3 first, store URL
            pdf_url = upload_pdf(att.pdf_bytes, att.filename)

            # Run full pipeline
            inv_id = process_pdf(
                pdf_bytes=att.pdf_bytes,
                original_filename=att.filename,
                pdf_url=pdf_url,
                source="gmail",
                gmail_message_id=att.message_id,
                gmail_sender=att.sender,
            )
            logger.info(
                "Gmail → pipeline OK: file=%s inv_id=%s url=%s",
                att.filename, inv_id, pdf_url
            )
        except PipelineError as exc:
            logger.error("Gmail → pipeline failed for %s: %s", att.filename, exc)
        except Exception as exc:
            logger.error("Gmail → unexpected error for %s: %s", att.filename, exc, exc_info=True)


def start_scheduler() -> None:
    global _scheduler
    from app.config import get_settings
    settings = get_settings()

    _scheduler = BackgroundScheduler(timezone="UTC")

    if settings.has_gmail:
        _scheduler.add_job(
            _gmail_poll_job,
            trigger=IntervalTrigger(hours=settings.gmail_poll_interval_hours),
            id="gmail_poll",
            name=f"Gmail invoice poll (every {settings.gmail_poll_interval_hours}h)",
            replace_existing=True,
            misfire_grace_time=300,
        )
        logger.info(
            "Gmail poll job scheduled every %d hours",
            settings.gmail_poll_interval_hours,
        )
    else:
        logger.info("Gmail not configured — poll job not scheduled")

    _scheduler.start()
    logger.info("Scheduler started with %d job(s)", len(_scheduler.get_jobs()))


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


def get_jobs_status() -> list[dict]:
    if not _scheduler:
        return []
    return [
        {
            "id": job.id,
            "name": job.name,
            "next_run": str(job.next_run_time) if job.next_run_time else None,
        }
        for job in _scheduler.get_jobs()
    ]
