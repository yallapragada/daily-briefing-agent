"""Saves the daily briefing HTML to disk and sends it via Gmail SMTP.

Per FR-R-07 the send is best-effort: any failure is logged at ERROR level
and returned as ``False`` — the saved file on disk is the durable copy, so
the orchestrator continues with exit code 0 even when email delivery fails.
"""
import logging
import smtplib
from email.mime.text import MIMEText
from pathlib import Path

from src.config import Config


logger = logging.getLogger(__name__)


REPORTS_DIR: str = "reports"
SMTP_HOST: str = "smtp.gmail.com"
SMTP_PORT: int = 587


def save_report(html: str, date_str: str) -> Path:
    """Write ``html`` to ``reports/briefing_{date_str}.html``.

    The ``reports/`` directory is created if it does not exist.

    Args:
        html: The full HTML document produced by Claude.
        date_str: Report date in ``YYYY-MM-DD`` form.

    Returns:
        The path of the written file.
    """
    out_dir = Path(REPORTS_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = (out_dir / f"briefing_{date_str}.html").resolve()
    path.write_text(html, encoding="utf-8")
    logger.info("Saved report to %s", path)
    return path


def send_email_report(html: str, date_str: str, config: Config) -> bool:
    """Send the HTML report to ``config.report_recipient`` via Gmail SMTP.

    Uses ``smtplib.SMTP('smtp.gmail.com', 587)`` with STARTTLS and
    authenticates with an app password (FR-R-06). Port 587 is used instead
    of 465 because some cloud providers (Paperspace included) block
    outbound 465. Per FR-R-07 this function never raises: any failure is
    logged at ERROR level and surfaced as the return value.

    Args:
        html: The full HTML body of the email.
        date_str: Report date in ``YYYY-MM-DD`` form (used in the subject).
        config: Loaded :class:`Config` with sender/app-password/recipient.

    Returns:
        ``True`` on successful send, ``False`` on any failure.
    """
    try:
        message = MIMEText(html, "html", "utf-8")
        message["Subject"] = f"Daily Briefing — {date_str}"
        message["From"] = config.gmail_sender
        message["To"] = config.report_recipient

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as smtp:
            smtp.starttls()
            smtp.login(config.gmail_sender, config.gmail_app_password)
            smtp.send_message(message)

        logger.info("Sent report to %s", config.report_recipient)
        return True
    except Exception as exc:
        logger.error("Failed to send report: %s", exc, exc_info=True)
        return False
