"""Tests for src/agents/market_agent.py — macro index fetch."""
import logging
from unittest.mock import MagicMock

import pandas as pd

from src.agents.market_agent import fetch_market_data
from src.config import MARKET_INDICES


# --- helpers ---------------------------------------------------------------


def _ok_ticker(prev: float, curr: float):
    """Mock a yfinance.Ticker whose history() returns a 2-row Close frame."""
    t = MagicMock()
    t.history.return_value = pd.DataFrame({"Close": [prev, curr]})
    return t


def _patch_per_symbol(mocker, by_symbol):
    """Mock yf.Ticker so each symbol resolves to its mock (or raises if Exception)."""
    def factory(symbol):
        value = by_symbol[symbol]
        if isinstance(value, Exception):
            raise value
        return value

    mocker.patch("src.agents.market_agent.yf.Ticker", side_effect=factory)


def _all_up_universe():
    """Build a by_symbol mapping where every configured index rises 100 → 102."""
    return {symbol: _ok_ticker(100.0, 102.0) for symbol in MARKET_INDICES.values()}


# --- spec case 1: happy path -----------------------------------------------


def test_happy_path_returns_all_nine_indices(mocker):
    _patch_per_symbol(mocker, _all_up_universe())

    result = fetch_market_data()

    assert result.success is True
    assert len(result.indices) == 9
    assert all(idx.available for idx in result.indices)
    assert all(idx.direction == "▲" for idx in result.indices)
    assert all(idx.change_pct > 0 for idx in result.indices)


# --- spec case 2: one index unavailable ------------------------------------


def test_one_index_failure_marks_only_that_one_unavailable(mocker, caplog):
    vix_symbol = MARKET_INDICES["VIX"]
    universe = _all_up_universe()
    universe[vix_symbol] = RuntimeError("VIX endpoint down")
    _patch_per_symbol(mocker, universe)

    caplog.set_level(logging.WARNING, logger="src.agents.market_agent")
    result = fetch_market_data()

    assert result.success is True
    assert len(result.indices) == 9
    by_name = {idx.name: idx for idx in result.indices}
    assert by_name["VIX"].available is False
    for name, idx in by_name.items():
        if name != "VIX":
            assert idx.available is True, f"{name} should be available"
    warnings = [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]
    assert any("VIX" in m for m in warnings), f"no WARNING mentioning VIX: {warnings}"


# --- spec case 3: two indices unavailable, other seven present -------------


def test_two_indices_fail_other_seven_still_available(mocker):
    universe = _all_up_universe()
    universe[MARKET_INDICES["VIX"]] = ValueError("vix")
    universe[MARKET_INDICES["Gold"]] = ValueError("gold")
    _patch_per_symbol(mocker, universe)

    result = fetch_market_data()

    assert result.success is True
    assert len(result.indices) == 9
    by_name = {idx.name: idx for idx in result.indices}
    assert by_name["VIX"].available is False
    assert by_name["Gold"].available is False
    available = [n for n, idx in by_name.items() if idx.available]
    assert len(available) == 7


# --- additional coverage ---------------------------------------------------


def test_all_indices_fail_returns_success_false(mocker):
    """Spec: success=True 'unless all indices fail'."""
    mocker.patch(
        "src.agents.market_agent.yf.Ticker",
        side_effect=RuntimeError("network down"),
    )

    result = fetch_market_data()

    assert result.success is False
    assert len(result.indices) == 9
    assert all(not idx.available for idx in result.indices)
    # Top-level error must summarize so the orchestrator log is actionable.
    assert result.error is not None
    assert "9" in result.error


def test_partial_failure_leaves_top_level_error_none(mocker):
    """Regression: error should only be set when ALL indices fail."""
    universe = _all_up_universe()
    universe[MARKET_INDICES["VIX"]] = ValueError("vix")
    _patch_per_symbol(mocker, universe)

    result = fetch_market_data()

    assert result.success is True
    assert result.error is None


def test_negative_change_uses_down_arrow(mocker):
    by_symbol = {symbol: _ok_ticker(100.0, 95.0) for symbol in MARKET_INDICES.values()}
    _patch_per_symbol(mocker, by_symbol)

    result = fetch_market_data()

    assert all(idx.direction == "▼" for idx in result.indices)
    assert all(idx.change_pct < 0 for idx in result.indices)


def test_indices_returned_in_spec_order(mocker):
    _patch_per_symbol(mocker, _all_up_universe())

    result = fetch_market_data()

    names_in_order = [idx.name for idx in result.indices]
    assert names_in_order == list(MARKET_INDICES.keys())


def test_index_data_carries_correct_symbol(mocker):
    _patch_per_symbol(mocker, _all_up_universe())

    result = fetch_market_data()

    by_name = {idx.name: idx for idx in result.indices}
    for name, expected_symbol in MARKET_INDICES.items():
        assert by_name[name].symbol == expected_symbol


def test_market_indices_config_has_all_nine_spec_names():
    """FR-M-01 lock-in: the 9 named indices are configured."""
    expected = {
        "S&P 500", "Nasdaq", "Dow", "Russell 2000", "10Y Treasury",
        "VIX", "Gold", "Crude Oil", "USD/INR",
    }
    assert set(MARKET_INDICES.keys()) == expected


def test_zero_prev_close_marks_index_unavailable(mocker):
    """Divide-by-zero guard: prev_close == 0 → treated as failure, not crash."""
    bad = MagicMock()
    bad.history.return_value = pd.DataFrame({"Close": [0.0, 100.0]})
    mocker.patch("src.agents.market_agent.yf.Ticker", return_value=bad)

    result = fetch_market_data()

    assert result.success is False
    assert all(not idx.available for idx in result.indices)


def test_index_with_short_history_marked_unavailable(mocker):
    """A single-row history (just-listed or stale) is treated as a failure."""
    short = MagicMock()
    short.history.return_value = pd.DataFrame({"Close": [100.0]})
    mocker.patch("src.agents.market_agent.yf.Ticker", return_value=short)

    result = fetch_market_data()

    assert result.success is False
    assert all(not idx.available for idx in result.indices)
