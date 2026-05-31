"""Tests for src/report_builder.py — file save + Gmail SMTP send."""
import logging
import smtplib
from unittest.mock import MagicMock

import pytest

from src.config import Config
from src.report_builder import save_report, send_email_report


# --- fixtures -------------------------------------------------------------


@pytest.fixture
def config_factory():
    """Build a Config with overridable fields."""
    def _make(**overrides) -> Config:
        defaults = {
            "anthropic_api_key": "sk-test",
            "news_api_key": "news-test",
            "gmail_sender": "sender@example.com",
            "gmail_app_password": "app pass",
            "report_recipient": "recipient@example.com",
            "portfolio_tickers": ["AAPL"],
        }
        defaults.update(overrides)
        return Config(**defaults)
    return _make


@pytest.fixture
def smtp_mock(mocker):
    """Mock smtplib.SMTP as a context manager that yields itself."""
    smtp = MagicMock(name="SMTP_instance")
    smtp.__enter__.return_value = smtp
    smtp.__exit__.return_value = False
    smtp_cls = mocker.patch("src.report_builder.smtplib.SMTP", return_value=smtp)
    return smtp_cls, smtp


# --- save_report (spec case 1) -------------------------------------------


def test_save_report_writes_file_at_expected_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    html = "<html><body>Hello</body></html>"

    path = save_report(html, "2026-05-23")

    expected = tmp_path / "reports" / "briefing_2026-05-23.html"
    assert path.resolve() == expected.resolve()
    assert expected.exists()
    assert expected.read_text(encoding="utf-8") == html


def test_save_report_creates_reports_dir_if_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert not (tmp_path / "reports").exists()

    save_report("<x/>", "2026-05-23")

    assert (tmp_path / "reports").is_dir()


def test_save_report_overwrites_existing_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "briefing_2026-05-23.html").write_text("stale")

    save_report("<fresh/>", "2026-05-23")

    assert (tmp_path / "reports" / "briefing_2026-05-23.html").read_text() == "<fresh/>"


# --- send_email_report success (spec case 2) -----------------------------


def test_send_email_report_calls_login_and_send_message(smtp_mock, config_factory):
    smtp_cls, smtp = smtp_mock
    cfg = config_factory()

    ok = send_email_report("<html/>", "2026-05-23", cfg)

    assert ok is True
    smtp_cls.assert_called_once_with("smtp.gmail.com", 587)
    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("sender@example.com", "app pass")
    smtp.send_message.assert_called_once()


def test_send_email_message_has_correct_headers_and_html(smtp_mock, config_factory):
    _, smtp = smtp_mock
    cfg = config_factory()

    send_email_report("<html><body>Hi</body></html>", "2026-05-23", cfg)

    message = smtp.send_message.call_args.args[0]
    assert message["From"] == "sender@example.com"
    assert message["To"] == "recipient@example.com"
    assert "2026-05-23" in message["Subject"]
    assert message.get_content_type() == "text/html"


# --- send_email_report failure (spec case 3) -----------------------------


def test_send_email_report_returns_false_on_smtp_error(mocker, config_factory, caplog):
    mocker.patch(
        "src.report_builder.smtplib.SMTP",
        side_effect=smtplib.SMTPAuthenticationError(535, b"auth failed"),
    )
    cfg = config_factory()

    caplog.set_level(logging.ERROR, logger="src.report_builder")
    ok = send_email_report("<html/>", "2026-05-23", cfg)

    assert ok is False
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert errors, "expected an ERROR log on send failure"


def test_send_email_report_returns_false_on_login_failure(mocker, config_factory):
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad creds")
    mocker.patch("src.report_builder.smtplib.SMTP", return_value=smtp)

    ok = send_email_report("<html/>", "2026-05-23", config_factory())

    assert ok is False
    smtp.send_message.assert_not_called()


def test_send_email_report_does_not_raise_on_unexpected_exception(mocker, config_factory):
    mocker.patch(
        "src.report_builder.smtplib.SMTP",
        side_effect=RuntimeError("network down"),
    )

    # Must not raise — the orchestrator depends on this being safe.
    ok = send_email_report("<html/>", "2026-05-23", config_factory())

    assert ok is False
