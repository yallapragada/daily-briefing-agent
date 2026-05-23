"""Tests for src/agents/stocks_agent.py — yfinance price + news fetch."""
import logging
from unittest.mock import MagicMock

import pandas as pd
import pytest

from src.agents.stocks_agent import fetch_stock_data


# --- helpers -----------------------------------------------------------------


def _make_ticker(closes, news=None):
    """Mock a yfinance.Ticker exposing a Close history + a .news list."""
    ticker = MagicMock()
    ticker.history.return_value = pd.DataFrame({"Close": list(closes)})
    ticker.news = news if news is not None else []
    return ticker


def _patch_factory(mocker, mapping):
    """Patch yf.Ticker(symbol) to look up symbol → mock ticker in mapping."""
    mocker.patch(
        "src.agents.stocks_agent.yf.Ticker",
        side_effect=lambda symbol: mapping[symbol],
    )


# --- spec case 1: happy path -------------------------------------------------


def test_happy_path_two_tickers_positions_and_pct(mocker):
    aapl = _make_ticker([195.0, 200.0])
    msft = _make_ticker([400.0, 405.0])
    _patch_factory(mocker, {"AAPL": aapl, "MSFT": msft})

    result = fetch_stock_data(["AAPL", "MSFT"])

    assert result.success is True
    assert len(result.positions) == 2
    by_ticker = {p.ticker: p for p in result.positions}
    assert by_ticker["AAPL"].current_price == 200.0
    assert by_ticker["AAPL"].prev_close == 195.0
    assert by_ticker["AAPL"].change_pct == pytest.approx((200 - 195) / 195 * 100)
    assert by_ticker["AAPL"].direction == "▲"
    assert by_ticker["MSFT"].change_pct == pytest.approx((405 - 400) / 400 * 100)
    assert result.error is None


# --- spec case 2: per-ticker failure isolated --------------------------------


def test_single_ticker_failure_skipped_other_succeeds(mocker, caplog):
    good = _make_ticker([100.0, 110.0])

    def factory(symbol):
        if symbol == "BAD":
            raise ValueError("yfinance: ticker not found")
        return good

    mocker.patch("src.agents.stocks_agent.yf.Ticker", side_effect=factory)

    caplog.set_level(logging.WARNING, logger="src.agents.stocks_agent")
    result = fetch_stock_data(["BAD", "GOOD"])

    assert result.success is True
    assert len(result.positions) == 1
    assert result.positions[0].ticker == "GOOD"
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("BAD" in m for m in warnings), f"no WARNING mentioning BAD: {warnings}"


# --- spec case 3: direction indicator on negative change ---------------------


def test_negative_change_uses_down_arrow(mocker):
    t = _make_ticker([200.0, 190.0])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FOO"])

    assert result.positions[0].direction == "▼"
    assert result.positions[0].change_pct < 0


# --- spec case 4: news deduplication ----------------------------------------


def test_news_deduplicates_identical_headlines_across_tickers(mocker):
    aapl = _make_ticker(
        [100.0, 105.0],
        news=[
            {"content": {"title": "Shared market news"}},
            {"content": {"title": "Apple-only news"}},
        ],
    )
    msft = _make_ticker(
        [100.0, 105.0],
        news=[
            {"content": {"title": "Shared market news"}},
            {"content": {"title": "MSFT-only news"}},
        ],
    )
    _patch_factory(mocker, {"AAPL": aapl, "MSFT": msft})

    result = fetch_stock_data(["AAPL", "MSFT"])

    shared = [n for n in result.news if "Shared market news" in n]
    assert len(shared) == 1
    assert shared[0].startswith("[AAPL] "), f"expected first-ticker prefix, got {shared[0]!r}"
    assert any("Apple-only news" in n for n in result.news)
    assert any("MSFT-only news" in n for n in result.news)


# --- spec case 5: all-tickers-fail ------------------------------------------


def test_all_tickers_fail_returns_success_with_empty_positions(mocker):
    mocker.patch(
        "src.agents.stocks_agent.yf.Ticker",
        side_effect=RuntimeError("network down"),
    )

    result = fetch_stock_data(["AAPL", "MSFT", "GOOG"])

    assert result.success is True
    assert result.positions == []
    assert result.news == []
    assert result.error is None


# --- extra coverage ---------------------------------------------------------


def test_news_capped_at_three_per_ticker(mocker):
    """FR-S-03: take up to 3 items per ticker."""
    news = [{"content": {"title": f"Headline {i}"}} for i in range(10)]
    t = _make_ticker([100.0, 101.0], news=news)
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FOO"])

    foo_news = [n for n in result.news if n.startswith("[FOO]")]
    assert len(foo_news) == 3


def test_news_prefixed_with_ticker_label(mocker):
    """FR-S-06: '[TICKER] Headline'."""
    t = _make_ticker([100.0, 101.0], news=[{"content": {"title": "Big move"}}])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["AAPL"])

    assert result.news == ["[AAPL] Big move"]


def test_news_supports_legacy_flat_title_format(mocker):
    """Older yfinance returned [{'title': ...}, ...] at top level."""
    t = _make_ticker([100.0, 101.0], news=[{"title": "Legacy headline"}])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["AAPL"])

    assert result.news == ["[AAPL] Legacy headline"]


def test_history_with_fewer_than_two_rows_skips_ticker(mocker, caplog):
    """A just-listed ticker with one Close row should be skipped, not crash."""
    short = _make_ticker([100.0])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=short)

    caplog.set_level(logging.WARNING, logger="src.agents.stocks_agent")
    result = fetch_stock_data(["NEW"])

    assert result.success is True
    assert result.positions == []
    assert any("NEW" in r.getMessage() for r in caplog.records if r.levelname == "WARNING")


def test_non_dict_news_item_ignored(mocker):
    """Defensive: a malformed news entry (e.g. a string) is silently dropped."""
    t = _make_ticker(
        [100.0, 101.0],
        news=["not a dict", {"content": {"title": "Real news"}}],
    )
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FOO"])

    assert result.news == ["[FOO] Real news"]


def test_empty_news_list_handled(mocker):
    t = _make_ticker([100.0, 101.0], news=[])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FOO"])

    assert result.news == []
    assert len(result.positions) == 1


def test_news_none_handled(mocker):
    """Some tickers return None for .news instead of an empty list."""
    t = _make_ticker([100.0, 101.0])
    t.news = None
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FOO"])

    assert result.news == []


def test_zero_prev_close_skips_ticker(mocker, caplog):
    t = _make_ticker([0.0, 100.0])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    caplog.set_level(logging.WARNING, logger="src.agents.stocks_agent")
    result = fetch_stock_data(["FOO"])

    assert result.positions == []


def test_zero_change_uses_up_arrow(mocker):
    """change_pct >= 0 → '▲' (spec: includes equality)."""
    t = _make_ticker([100.0, 100.0])
    mocker.patch("src.agents.stocks_agent.yf.Ticker", return_value=t)

    result = fetch_stock_data(["FLAT"])

    assert result.positions[0].direction == "▲"
    assert result.positions[0].change_pct == 0.0
