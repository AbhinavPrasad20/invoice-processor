"""
Gmail integration service.

OAuth2 flow:
  1. Run `python -m app.services.gmail_service setup` once to authenticate.
     This saves tokens to secrets/gmail_token.json.
  2. The scheduler then calls poll_inbox() every N minutes automatically.

Design principles:
  - One email = one PDF attachment = one invoice processing run
  - Processed emails get a "Invoice/Processed" label added + are never re-read
  - Errors are logged and the email is labeled "Invoice/Error" — not skipped silently
"""
from __future__ import annotations
import base64
import logging
import os
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",   # needed to add labels
]

PROCESSED_LABEL = "Invoice/Processed"
ERROR_LABEL = "Invoice/Error"


@dataclass
class GmailAttachment:
    message_id: str
    subject: str
    sender: str
    received_at: str
    filename: str
    pdf_bytes: bytes


def _build_service():
    """Build an authenticated Gmail API service client."""
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from app.config import get_settings

    settings = get_settings()
    creds: Credentials | None = None

    if os.path.exists(settings.gmail_token_file):
        creds = Credentials.from_authorized_user_file(settings.gmail_token_file, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            _save_token(creds, settings.gmail_token_file)
        else:
            raise RuntimeError(
                f"Gmail token not found or expired. "
                f"Run: python -m app.services.gmail_service setup"
            )

    return build("gmail", "v1", credentials=creds)


def _save_token(creds, token_file: str) -> None:
    os.makedirs(os.path.dirname(token_file), exist_ok=True)
    with open(token_file, "w") as f:
        f.write(creds.to_json())
    logger.info("Gmail token refreshed and saved to %s", token_file)


def setup_oauth() -> None:
    """
    Interactive OAuth2 setup. Run once from the terminal.
    Opens a browser for Google consent and saves the token to disk.
    """
    from google_auth_oauthlib.flow import InstalledAppFlow
    from app.config import get_settings

    settings = get_settings()
    if not os.path.exists(settings.gmail_credentials_file):
        print(f"\n❌  Credentials file not found: {settings.gmail_credentials_file}")
        print("    Download it from Google Cloud Console → APIs & Services → Credentials")
        print("    (OAuth 2.0 Client ID → Desktop app type)\n")
        return

    flow = InstalledAppFlow.from_client_secrets_file(settings.gmail_credentials_file, SCOPES)
    creds = flow.run_local_server(port=0)
    _save_token(creds, settings.gmail_token_file)
    print(f"\n✅  Gmail authorised. Token saved to {settings.gmail_token_file}\n")


def _get_or_create_label(service, label_name: str) -> str:
    """Return label ID for a given name, creating it if it doesn't exist."""
    result = service.users().labels().list(userId="me").execute()
    for label in result.get("labels", []):
        if label["name"] == label_name:
            return label["id"]

    # Create it
    body = {
        "name": label_name,
        "labelListVisibility": "labelShow",
        "messageListVisibility": "show",
    }
    created = service.users().labels().create(userId="me", body=body).execute()
    logger.info("Created Gmail label: %s", label_name)
    return created["id"]


def _add_label(service, message_id: str, label_id: str) -> None:
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"addLabelIds": [label_id], "removeLabelIds": []},
    ).execute()


def poll_inbox() -> list[GmailAttachment]:
    """
    Poll Gmail inbox for unread emails with PDF attachments.
    Returns a list of GmailAttachment objects (one per PDF).
    Marks processed emails with the 'Invoice/Processed' label.
    """
    from app.config import get_settings
    settings = get_settings()

    if not settings.has_gmail:
        logger.warning("Gmail not configured — skipping poll")
        return []

    try:
        service = _build_service()
    except RuntimeError as exc:
        logger.warning("Gmail service unavailable: %s", exc)
        return []

    processed_label_id = _get_or_create_label(service, PROCESSED_LABEL)
    error_label_id = _get_or_create_label(service, ERROR_LABEL)

    # Query: unread, has PDF, not already processed
    query_parts = [
        "is:unread",
        "has:attachment",
        f'-label:"{PROCESSED_LABEL}"',
        f'-label:"{ERROR_LABEL}"',
    ]
    if settings.gmail_label_filter:
        query_parts.append(f'label:"{settings.gmail_label_filter}"')
    if settings.gmail_target_address:
        query_parts.append(f'to:{settings.gmail_target_address}')

    query = " ".join(query_parts)
    logger.info("Gmail poll query: %s", query)

    results = service.users().messages().list(userId="me", q=query, maxResults=50).execute()
    messages = results.get("messages", [])
    logger.info("Gmail: found %d candidate messages", len(messages))

    attachments: list[GmailAttachment] = []

    for msg_ref in messages:
        msg_id = msg_ref["id"]
        try:
            message = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
            found = _extract_pdf_attachments(service, message)

            if not found:
                # Email has no PDF — label as processed so we don't re-check
                _add_label(service, msg_id, processed_label_id)
                continue

            attachments.extend(found)
            _add_label(service, msg_id, processed_label_id)
            logger.info("Gmail: processed message %s (%d PDF(s))", msg_id, len(found))

        except Exception as exc:
            logger.error("Gmail: error processing message %s: %s", msg_id, exc, exc_info=True)
            try:
                _add_label(service, msg_id, error_label_id)
            except Exception:
                pass

    return attachments


def _extract_pdf_attachments(service, message: dict[str, Any]) -> list[GmailAttachment]:
    """Extract all PDF attachments from a Gmail message."""
    payload = message.get("payload", {})
    headers = {h["name"]: h["value"] for h in payload.get("headers", [])}

    subject = headers.get("Subject", "(no subject)")
    sender = headers.get("From", "unknown")
    received_at = headers.get("Date", "")
    msg_id = message["id"]

    results: list[GmailAttachment] = []

    def walk_parts(parts: list[dict]) -> None:
        for part in parts:
            # Recurse into nested multipart
            if part.get("mimeType", "").startswith("multipart"):
                walk_parts(part.get("parts", []))
                continue

            if part.get("mimeType") not in ("application/pdf", "application/octet-stream"):
                continue

            filename = part.get("filename", "")
            if not filename.lower().endswith(".pdf"):
                continue

            body = part.get("body", {})
            attachment_id = body.get("attachmentId")
            if not attachment_id:
                continue

            attachment = service.users().messages().attachments().get(
                userId="me", messageId=msg_id, id=attachment_id
            ).execute()

            pdf_bytes = base64.urlsafe_b64decode(attachment["data"])
            results.append(GmailAttachment(
                message_id=msg_id,
                subject=subject,
                sender=sender,
                received_at=received_at,
                filename=filename,
                pdf_bytes=pdf_bytes,
            ))

    walk_parts(payload.get("parts", []))

    # Single-part message (rare but valid)
    if not results and payload.get("mimeType") == "application/pdf":
        body = payload.get("body", {})
        attachment_id = body.get("attachmentId")
        if attachment_id:
            attachment = service.users().messages().attachments().get(
                userId="me", messageId=msg_id, id=attachment_id
            ).execute()
            results.append(GmailAttachment(
                message_id=msg_id,
                subject=subject,
                sender=sender,
                received_at=received_at,
                filename=f"{subject[:40]}.pdf",
                pdf_bytes=base64.urlsafe_b64decode(attachment["data"]),
            ))

    return results


# ── CLI setup helper ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "setup":
        setup_oauth()
    else:
        print("Usage: python -m app.services.gmail_service setup")
