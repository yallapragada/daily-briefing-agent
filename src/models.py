"""Dataclasses for the daily briefing pipeline.

Every agent returns one of these result objects with a ``success`` flag so the
orchestrator can render partial failures without crashing the run.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class EmailItem:
    """A single Gmail message captured for the briefing."""

    sender: str
    subject: str
    date: str
    snippet: str


@dataclass
class EmailResult:
    """Result returned by the email agent."""

    success: bool
    emails: list[EmailItem] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class PositionData:
    """Per-ticker price snapshot used in the portfolio section."""

    ticker: str
    current_price: float
    prev_close: float
    change_pct: float
    direction: str  # "▲" or "▼"


@dataclass
class StocksResult:
    """Result returned by the stocks agent."""

    success: bool
    positions: list[PositionData] = field(default_factory=list)
    news: list[str] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class IndexData:
    """A single market index reading."""

    name: str
    symbol: str
    current_price: float
    change_pct: float
    direction: str
    available: bool = True


@dataclass
class MarketResult:
    """Result returned by the market agent."""

    success: bool
    indices: list[IndexData] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class ArticleData:
    """A single news article surfaced by the news agent."""

    title: str
    source: str
    description: str
    url: str


@dataclass
class NewsResult:
    """Result returned by the news agent for one topic query."""

    success: bool
    topic: str
    articles: list[ArticleData] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class BriefingData:
    """Complete bundle passed to Claude for summarization.

    News results are split into two dicts driven by config so adding/removing
    countries or topic queries does not require touching the dataclass shape.
    """

    generated_at: datetime
    email_result: EmailResult
    stocks_result: StocksResult
    market_result: MarketResult
    top_headlines: dict[str, NewsResult]
    topics: dict[str, NewsResult]
