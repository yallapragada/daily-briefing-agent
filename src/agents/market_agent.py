"""Market agent — daily performance for the macro index list in config.

Each index in :data:`src.config.MARKET_INDICES` is fetched independently.
A per-index failure is logged at WARNING and the result still includes that
index with ``available=False`` so the report can render an explicit
"unavailable" marker (FR-M-04). The overall :class:`MarketResult` is
``success=True`` unless every index fails.
"""
import logging
from typing import Any

import yfinance as yf

from src.config import MARKET_INDICES
from src.models import IndexData, MarketResult


logger = logging.getLogger(__name__)


def _read_index(name: str, symbol: str) -> IndexData:
    """Fetch a single index. Raises on failure for the caller to catch."""
    history = yf.Ticker(symbol).history(period="2d")
    closes = history["Close"]
    if len(closes) < 2:
        raise ValueError(f"{symbol}: history returned fewer than 2 closes")
    prev = float(closes.iloc[-2])
    curr = float(closes.iloc[-1])
    if prev == 0:
        raise ValueError(f"{symbol}: previous close was zero")
    change_pct = (curr - prev) / prev * 100.0
    direction = "▲" if change_pct >= 0 else "▼"
    return IndexData(
        name=name,
        symbol=symbol,
        current_price=curr,
        change_pct=change_pct,
        direction=direction,
        available=True,
    )


def _unavailable(name: str, symbol: str) -> IndexData:
    """Placeholder IndexData for an index that could not be fetched."""
    return IndexData(
        name=name,
        symbol=symbol,
        current_price=0.0,
        change_pct=0.0,
        direction="▼",
        available=False,
    )


def fetch_market_data() -> MarketResult:
    """Fetch daily performance for all indices in :data:`MARKET_INDICES`.

    Returns:
        A :class:`MarketResult` with one :class:`IndexData` per configured
        index (in declaration order). ``success`` is ``True`` if at least one
        index succeeded, ``False`` only if all failed.
    """
    indices: list[IndexData] = []
    available_count = 0

    for name, symbol in MARKET_INDICES.items():
        try:
            indices.append(_read_index(name, symbol))
            available_count += 1
        except Exception as exc:
            logger.warning("Index %s (%s) unavailable: %s", name, symbol, exc)
            indices.append(_unavailable(name, symbol))

    success = available_count > 0
    error = None if success else f"all {len(indices)} indices unavailable"
    if not success:
        logger.error("All %d market indices failed", len(indices))
    logger.info("Market: %d/%d indices available", available_count, len(indices))
    return MarketResult(success=success, indices=indices, error=error)
