"""Gmail agent — fetches the user's recent inbox via the Gmail API.

Authentication uses OAuth 2.0. The long-lived refresh token is cached in
``token.json``; the OAuth client-secrets file (downloaded from the Google
Cloud console) lives at ``gmail_oauth_credentials.json`` and is used only by
the one-time authorization script.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from src.exceptions import GmailAuthError
from src.models import EmailItem, EmailResult


logger = logging.getLogger(__name__)


SCOPES: list[str] = ["https://www.googleapis.com/auth/gmail.readonly"]
TOKEN_PATH: str = "token.json"
GMAIL_OAUTH_CLIENT_PATH: str = "gmail_oauth_credentials.json"
SNIPPET_MAX_CHARS: int = 300
EXCLUDE_CATEGORIES_QUERY: str = "-category:promotions -category:social"


def get_gmail_service():
    """Return an authenticated Gmail API service.

    Loads cached credentials from :data:`TOKEN_PATH`. If the token is expired
    but refreshable, it is refreshed and the new token persisted back to disk.
    Raises :class:`GmailAuthError` if no token exists or the credentials
    cannot be made valid (the user must then run
    ``scripts/authorize_gmail.py``).

    Returns:
        A ``googleapiclient.discovery.Resource`` for the Gmail v1 API.
    """
    if not os.path.exists(TOKEN_PATH):
        raise GmailAuthError(
            f"Gmail token file not found at {TOKEN_PATH!r}. "
            f"Run scripts/authorize_gmail.py to authorize."
        )

    creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_PATH, "w") as fp:
            fp.write(creds.to_json())

    if not creds or not creds.valid:
        raise GmailAuthError("Gmail credentials are invalid; re-authorize.")

    return build("gmail", "v1", credentials=creds)


def _header_value(headers: list[dict[str, str]], name: str) -> str:
    """Return the value of the first header matching ``name`` (case-insensitive)."""
    target = name.lower()
    for h in headers:
        if h.get("name", "").lower() == target:
            return h.get("value", "")
    return ""


def _build_query(now: datetime) -> str:
    """Build the Gmail search query for the last 24h, excluding categories."""
    cutoff = now - timedelta(days=1)
    return f"after:{cutoff.strftime('%Y/%m/%d')} {EXCLUDE_CATEGORIES_QUERY}"


def fetch_recent_emails(max_results: int = 50) -> EmailResult:
    """Fetch emails received in the last 24 hours, excluding Promotions/Social.

    Args:
        max_results: Maximum number of messages to return. Defaults to 50 per
            FR-E-05 to keep the briefing prompt within token limits.

    Returns:
        An :class:`EmailResult`. On any exception (auth, network, API),
        ``success`` is ``False`` and ``error`` contains the exception text;
        the orchestrator can then render an error card without crashing.
    """
    try:
        service = get_gmail_service()
        query = _build_query(datetime.now(tz=timezone.utc))

        listing = (
            service.users()
            .messages()
            .list(userId="me", q=query, maxResults=max_results)
            .execute()
        )
        message_refs = listing.get("messages", [])

        emails: list[EmailItem] = []
        for ref in message_refs:
            full = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=ref["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                )
                .execute()
            )
            headers = full.get("payload", {}).get("headers", [])
            snippet = (full.get("snippet") or "")[:SNIPPET_MAX_CHARS]
            emails.append(
                EmailItem(
                    sender=_header_value(headers, "From"),
                    subject=_header_value(headers, "Subject"),
                    date=_header_value(headers, "Date"),
                    snippet=snippet,
                )
            )

        logger.info("Fetched %d emails", len(emails))
        return EmailResult(success=True, emails=emails)

    except Exception as exc:
        logger.warning("Email fetch failed: %s", exc)
        return EmailResult(success=False, error=str(exc))
