"""Tests for src/orchestrator.py — wires agents → Claude → save + send."""
import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.config import Config
from src.models import (
    EmailItem,
    EmailResult,
    IndexData,
    MarketResult,
    NewsResult,
    PositionData,
    StocksResult,
)
from src.orchestrator import _setup_logging, run_briefing


# --- fixtures -------------------------------------------------------------


def _ok_news(topic: str) -> NewsResult:
    return NewsResult(success=True, topic=topic, articles=[])


def _make_config() -> Config:
    return Config(
        anthropic_api_key="sk-test",
        news_api_key="news-test",
        gmail_sender="sender@example.com",
        gmail_app_password="app pass",
        report_recipient="recipient@example.com",
        portfolio_tickers=["AAPL", "MSFT"],
    )


@pytest.fixture
def mocks(mocker):
    """Mock every external boundary the orchestrator touches."""
    cfg = _make_config()
    mocker.patch("src.orchestrator.load_config", return_value=cfg)
    mocker.patch("src.orchestrator._setup_logging")

    email_ok = EmailResult(
        success=True,
        emails=[EmailItem(sender="a@x.com", subject="s", date="d", snippet="snip")],
    )
    stocks_ok = StocksResult(
        success=True,
        positions=[
            PositionData(
                ticker="AAPL",
                current_price=200.0,
                prev_close=195.0,
                change_pct=2.56,
                direction="▲",
            ),
        ],
    )
    market_ok = MarketResult(
        success=True,
        indices=[
            IndexData(
                name="S&P 500",
                symbol="^GSPC",
                current_price=5000.0,
                change_pct=0.5,
                direction="▲",
            ),
        ],
    )
    top_headlines_ok = {
        "us": _ok_news("United States"),
        "in": _ok_news("India"),
    }
    topics_ok = {
        slug: _ok_news(slug)
        for slug in (
            "inflation",
            "wall_street",
            "anthropic",
            "economy",
            "jobs_report",
            "fairfax_county",
            "loudoun_county",
            "vizag",
        )
    }

    email_mock = mocker.patch(
        "src.orchestrator.fetch_recent_emails", return_value=email_ok
    )
    stocks_mock = mocker.patch(
        "src.orchestrator.fetch_stock_data", return_value=stocks_ok
    )
    market_mock = mocker.patch(
        "src.orchestrator.fetch_market_data", return_value=market_ok
    )
    top_headlines_mock = mocker.patch(
        "src.orchestrator.fetch_all_top_headlines", return_value=top_headlines_ok
    )
    topics_mock = mocker.patch(
        "src.orchestrator.fetch_all_topics", return_value=topics_ok
    )

    fake_msg = MagicMock()
    fake_msg.content = [MagicMock(text="<html>Claude output</html>")]
    fake_msg.stop_reason = "end_turn"  # normal completion (vs "max_tokens")
    fake_client = MagicMock()
    fake_client.messages.create.return_value = fake_msg
    anthropic_cls = mocker.patch(
        "src.orchestrator.anthropic.Anthropic", return_value=fake_client
    )

    save_mock = mocker.patch(
        "src.orchestrator.save_report",
        return_value=Path("/tmp/briefing.html"),
    )
    send_mock = mocker.patch("src.orchestrator.send_email_report", return_value=True)

    return {
        "config": cfg,
        "email": email_mock,
        "stocks": stocks_mock,
        "market": market_mock,
        "top_headlines": top_headlines_mock,
        "topics": topics_mock,
        "anthropic_cls": anthropic_cls,
        "anthropic_client": fake_client,
        "save": save_mock,
        "send": send_mock,
    }


# --- spec case 1: full happy path -----------------------------------------


def test_happy_path_returns_zero_and_calls_save_and_send(mocks):
    exit_code = run_briefing()

    assert exit_code == 0
    mocks["save"].assert_called_once()
    mocks["send"].assert_called_once()


def test_claude_html_is_passed_through_to_save_and_send(mocks):
    run_briefing()

    save_html = mocks["save"].call_args.args[0]
    send_html = mocks["send"].call_args.args[0]
    assert save_html == "<html>Claude output</html>"
    assert send_html == "<html>Claude output</html>"


def test_anthropic_client_called_with_configured_model_and_max_tokens(mocks):
    run_briefing()

    mocks["anthropic_cls"].assert_called_once_with(api_key="sk-test")
    create_kwargs = mocks["anthropic_client"].messages.create.call_args.kwargs
    assert create_kwargs["model"] == "claude-sonnet-4-20250514"
    assert create_kwargs["max_tokens"] == 4096
    assert create_kwargs["messages"][0]["role"] == "user"


# --- spec case 2: one agent fails, orchestrator continues -----------------


def test_one_agent_failure_orchestrator_continues_and_returns_zero(mocks, caplog):
    failed = EmailResult(success=False, error="auth expired")
    mocks["email"].return_value = failed

    caplog.set_level(logging.WARNING, logger="src.orchestrator")
    exit_code = run_briefing()

    assert exit_code == 0
    mocks["save"].assert_called_once()
    mocks["send"].assert_called_once()
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("email" in m.lower() for m in warnings), (
        f"expected a WARNING mentioning the failed email agent: {warnings}"
    )


# --- spec case 3: Claude API fails ----------------------------------------


def test_claude_api_failure_returns_one_and_skips_save(mocks, caplog):
    mocks["anthropic_client"].messages.create.side_effect = RuntimeError("api down")

    caplog.set_level(logging.ERROR, logger="src.orchestrator")
    exit_code = run_briefing()

    assert exit_code == 1
    mocks["save"].assert_not_called()
    mocks["send"].assert_not_called()
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert errors, "expected at least one ERROR log on Claude failure"


def test_claude_returns_malformed_response_returns_one(mocks):
    """If content[0] is missing or .text isn't present, treat as OrchestratorError."""
    bad_msg = MagicMock()
    bad_msg.content = []  # empty
    mocks["anthropic_client"].messages.create.return_value = bad_msg

    exit_code = run_briefing()

    assert exit_code == 1
    mocks["save"].assert_not_called()


def test_truncated_response_logs_warning_but_still_saves(mocks, caplog):
    """stop_reason='max_tokens' = Claude hit the cap and the HTML is incomplete."""
    truncated = MagicMock()
    truncated.content = [MagicMock(text="<html>partial...")]
    truncated.stop_reason = "max_tokens"
    mocks["anthropic_client"].messages.create.return_value = truncated

    caplog.set_level(logging.WARNING, logger="src.orchestrator")
    exit_code = run_briefing()

    # The (partial) report is still saved + sent — better than no report.
    assert exit_code == 0
    mocks["save"].assert_called_once()
    mocks["send"].assert_called_once()
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("max_tokens" in m.lower() or "truncat" in m.lower() for m in warnings), (
        f"expected WARNING about truncation: {warnings}"
    )


def test_end_turn_stop_reason_logs_no_truncation_warning(mocks, caplog):
    """Happy-path stop_reason='end_turn' must not produce the truncation WARNING."""
    caplog.set_level(logging.WARNING, logger="src.orchestrator")
    run_briefing()

    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    for w in warnings:
        assert "max_tokens" not in w.lower() and "truncat" not in w.lower(), (
            f"unexpected truncation WARNING on clean run: {w!r}"
        )


# --- spec case 4: email send fails ----------------------------------------


def test_email_send_failure_still_returns_zero_and_saves(mocks):
    mocks["send"].return_value = False

    exit_code = run_briefing()

    assert exit_code == 0
    mocks["save"].assert_called_once()
    mocks["send"].assert_called_once()


# --- additional coverage --------------------------------------------------


def test_setup_logging_creates_logs_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    root.handlers = []
    try:
        _setup_logging("INFO")
        assert (tmp_path / "logs").is_dir()
    finally:
        # Close + restore handlers so other tests aren't affected.
        for h in root.handlers:
            try:
                h.close()
            except Exception:
                pass
        root.handlers = saved_handlers


def test_setup_logging_is_idempotent(tmp_path, monkeypatch):
    """Repeated calls must not stack duplicate file handlers."""
    monkeypatch.chdir(tmp_path)
    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    root.handlers = []
    try:
        _setup_logging("INFO")
        _setup_logging("INFO")  # second call: must be a no-op
        file_handlers = [
            h for h in root.handlers
            if isinstance(h, logging.handlers.TimedRotatingFileHandler)
        ]
        assert len(file_handlers) == 1
    finally:
        for h in root.handlers:
            try:
                h.close()
            except Exception:
                pass
        root.handlers = saved_handlers


def test_failed_top_headline_country_propagates_to_briefing(mocks):
    """A 401/429 on top-headlines must still produce a report (success=False entry)."""
    mocks["top_headlines"].return_value = {
        "us": NewsResult(success=False, topic="United States", error="HTTP 500"),
        "in": _ok_news("India"),
    }

    exit_code = run_briefing()

    assert exit_code == 0
    mocks["save"].assert_called_once()


def test_failed_topic_query_propagates_to_briefing(mocks):
    """One topic failing must not abort the run."""
    new_topics = {slug: _ok_news(slug) for slug in (
        "inflation", "wall_street", "anthropic", "economy",
        "jobs_report", "fairfax_county", "loudoun_county",
    )}
    new_topics["vizag"] = NewsResult(success=False, topic="vizag", error="HTTP 429")
    mocks["topics"].return_value = new_topics

    exit_code = run_briefing()

    assert exit_code == 0
    mocks["save"].assert_called_once()


def test_unexpected_top_level_exception_returns_one(mocker, mocks, caplog):
    """A bug anywhere outside the Claude path must still produce exit 1 (CRITICAL)."""
    mocker.patch(
        "src.orchestrator.build_prompt",
        side_effect=RuntimeError("prompt builder exploded"),
    )

    caplog.set_level(logging.CRITICAL, logger="src.orchestrator")
    exit_code = run_briefing()

    assert exit_code == 1
    criticals = [r.getMessage() for r in caplog.records if r.levelname == "CRITICAL"]
    assert criticals, "expected a CRITICAL log on unhandled exception"
