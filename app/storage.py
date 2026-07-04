"""
AWS S3 storage service.

Handles:
  - PDF upload from bytes → returns public S3 URL (stored in invoice record)
  - Pre-signed URL generation for secure browser viewing (15 min TTL)

When AWS credentials are not configured, returns a local mock URL so the
rest of the pipeline keeps working in dev mode.
"""
from __future__ import annotations
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)

_MOCK_URL_PREFIX = "mock://s3/invoices"


def upload_pdf(pdf_bytes: bytes, original_filename: str) -> str:
    """
    Upload PDF bytes to S3.
    Returns the S3 object URL (s3://bucket/key) stored as pdf_url in the invoice.
    Falls back to a mock URL if S3 is not configured.
    """
    from app.config import get_settings
    settings = get_settings()

    if not settings.has_s3:
        mock_url = f"{_MOCK_URL_PREFIX}/{datetime.now().strftime('%Y/%m')}/{uuid.uuid4().hex[:12]}_{original_filename}"
        logger.info("S3 not configured — using mock URL: %s", mock_url)
        return mock_url

    try:
        import boto3
        s3 = boto3.client(
            "s3",
            region_name=settings.aws_s3_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )
        key = _build_key(original_filename)
        s3.put_object(
            Bucket=settings.aws_s3_bucket_name,
            Key=key,
            Body=pdf_bytes,
            ContentType="application/pdf",
            ServerSideEncryption="AES256",
        )
        url = f"s3://{settings.aws_s3_bucket_name}/{key}"
        logger.info("S3 upload OK: %s (%d bytes)", url, len(pdf_bytes))
        return url
    except Exception as exc:
        logger.error("S3 upload failed: %s", exc, exc_info=True)
        # Return a mock URL so the pipeline can still complete
        return f"{_MOCK_URL_PREFIX}/upload-failed/{original_filename}"


def get_presigned_url(pdf_url: str) -> str | None:
    """
    Generate a pre-signed HTTPS URL from an S3 URL (s3://bucket/key).
    Valid for aws_s3_presign_expiry_seconds (default 15 min).
    Returns None if the URL is not an S3 URL or S3 is not configured.
    """
    from app.config import get_settings
    settings = get_settings()

    if not pdf_url or not pdf_url.startswith("s3://"):
        # For mock:// URLs or Gmail URLs, return as-is
        return pdf_url if pdf_url else None

    if not settings.has_s3:
        logger.warning("S3 not configured — cannot generate pre-signed URL for %s", pdf_url)
        return None

    try:
        import boto3
        # Parse s3://bucket/key
        path = pdf_url[len("s3://"):]
        bucket, _, key = path.partition("/")

        s3 = boto3.client(
            "s3",
            region_name=settings.aws_s3_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=settings.aws_s3_presign_expiry_seconds,
        )
        return url
    except Exception as exc:
        logger.error("Pre-signed URL generation failed for %s: %s", pdf_url, exc)
        return None


def _build_key(filename: str) -> str:
    """Build a namespaced S3 key: invoices/YYYY/MM/{uuid}_{sanitised_filename}"""
    from app.config import get_settings
    settings = get_settings()
    now = datetime.now()
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)
    unique = uuid.uuid4().hex[:12]
    return f"{settings.aws_s3_prefix}/{now.year}/{now.month:02d}/{unique}_{safe_name}"
