"""Stocks agent — yfinance-based portfolio prices and per-ticker headlines.

Per-ticker failures are isolated: one bad symbol does not poison the whole
result. The overall :class:`StocksResult` is returned with ``success=True``
as long as the call itself does not blow up, even if every ticker fails.
"""
import logging
from typing import Any

import yfinance as yf

from src.models import PositionData, StocksResult


logger = logging.getLogger(__name__)


MAX_NEWS_PER_TICKER: int = 3


def _extract_title(item: Any) -> str:
    """Return the headline from a yfinance news entry, supporting both shapes.

    yfinance 0.2.5x wraps news under a ``content`` sub-dict; older releases
    placed ``title`` at the top level. Returns an empty string if neither
    shape matches.
    """
    if not isinstance(item, dict):
        return ""
    content = item.get("content")
    if isinstance(content, dict):
        return content.get("title", "") or ""
    return item.get("title", "") or ""


def _position_from_history(ticker: str, history: Any) -> PositionData:
    """Build a :class:`PositionData` from a 2-day yfinance history frame."""
    closes = history["Close"]
    if len(closes) < 2:
        raise ValueError(f"{ticker}: history returned fewer than 2 closes")
    prev = float(closes.iloc[-2])
    curr = float(closes.iloc[-1])
    if prev == 0:
        raise ValueError(f"{ticker}: previous close was zero")
    change_pct = (curr - prev) / prev * 100.0
    direction = "▲" if change_pct >= 0 else "▼"
    return PositionData(
        ticker=ticker,
        current_price=curr,
        prev_close=prev,
        change_pct=change_pct,
        direction=direction,
    )


def fetch_stock_data(tickers: list[str]) -> StocksResult:
    """Fetch latest prices and headlines for ``tickers``.

    For each ticker, calls ``yf.Ticker(t).history(period='2d')`` to derive
    current/previous close + % change, and ``yf.Ticker(t).news`` for up to
    :data:`MAX_NEWS_PER_TICKER` headlines (deduplicated by exact title across
    tickers, prefixed with ``[TICKER]``).

    Args:
        tickers: List of symbols (case-insensitive; normalized to uppercase).

    Returns:
        A :class:`StocksResult` with ``success=True`` whose ``positions`` and
        ``news`` contain only the entries that succeeded. Per-ticker failures
        are logged at WARNING.
    """
    positions: list[PositionData] = []
    news: list[str] = []
    seen_titles: set[str] = set()

    for raw in tickers:
        ticker = raw.upper()
        try:
            yt = yf.Ticker(ticker)
            history = yt.history(period="2d")
            positions.append(_position_from_history(ticker, history))

            for item in (yt.news or [])[:MAX_NEWS_PER_TICKER]:
                title = _extract_title(item)
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                news.append(f"[{ticker}] {title}")
        except Exception as exc:
            logger.warning("Skipping ticker %s: %s", ticker, exc)
            continue

    logger.info(
        "Stocks: fetched %d positions, %d unique headlines",
        len(positions),
        len(news),
    )
    return StocksResult(success=True, positions=positions, news=news)
