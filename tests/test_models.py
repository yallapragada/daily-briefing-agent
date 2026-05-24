"""Tests for src/models.py — dataclass field defaults and __repr__."""
from datetime import datetime, timezone

import pytest

from src.models import (
    ArticleData,
    BriefingData,
    EmailItem,
    EmailResult,
    IndexData,
    MarketResult,
    NewsResult,
    PositionData,
    StocksResult,
)


# --- EmailItem / EmailResult ---


def test_email_item_fields():
    item = EmailItem(
        sender="alice@example.com",
        subject="Hello",
        date="2026-05-23",
        snippet="Hi there",
    )
    assert item.sender == "alice@example.com"
    assert item.subject == "Hello"
    assert item.date == "2026-05-23"
    assert item.snippet == "Hi there"


def test_email_result_defaults():
    result = EmailResult(success=True)
    assert result.success is True
    assert result.emails == []
    assert result.error is None


def test_email_result_with_items():
    item = EmailItem(sender="a", subject="b", date="c", snippet="d")
    result = EmailResult(success=True, emails=[item])
    assert len(result.emails) == 1
    assert result.emails[0] is item


def test_email_result_failure():
    result = EmailResult(success=False, error="auth failed")
    assert result.success is False
    assert result.error == "auth failed"
    assert result.emails == []


def test_email_result_emails_default_is_independent():
    """field(default_factory=list) must produce a fresh list per instance."""
    a = EmailResult(success=True)
    b = EmailResult(success=True)
    a.emails.append(EmailItem(sender="x", subject="y", date="z", snippet="w"))
    assert b.emails == []


# --- PositionData / StocksResult ---


def test_position_data_fields():
    pos = PositionData(
        ticker="AAPL",
        current_price=200.0,
        prev_close=195.0,
        change_pct=2.56,
        direction="▲",
    )
    assert pos.ticker == "AAPL"
    assert pos.current_price == 200.0
    assert pos.prev_close == 195.0
    assert pos.change_pct == pytest.approx(2.56)
    assert pos.direction == "▲"


def test_stocks_result_defaults():
    result = StocksResult(success=True)
    assert result.success is True
    assert result.positions == []
    assert result.news == []
    assert result.error is None


def test_stocks_result_default_lists_independent():
    a = StocksResult(success=True)
    b = StocksResult(success=True)
    a.news.append("[AAPL] up")
    a.positions.append(
        PositionData(ticker="AAPL", current_price=1, prev_close=1, change_pct=0, direction="▲")
    )
    assert b.news == []
    assert b.positions == []


# --- IndexData / MarketResult ---


def test_index_data_default_available_true():
    idx = IndexData(
        name="S&P 500", symbol="^GSPC", current_price=5000.0, change_pct=0.5, direction="▲"
    )
    assert idx.available is True


def test_index_data_unavailable():
    idx = IndexData(
        name="VIX",
        symbol="^VIX",
        current_price=0.0,
        change_pct=0.0,
        direction="▼",
        available=False,
    )
    assert idx.available is False


def test_market_result_defaults():
    result = MarketResult(success=True)
    assert result.success is True
    assert result.indices == []
    assert result.error is None


# --- ArticleData / NewsResult ---


def test_article_data_fields():
    art = ArticleData(
        title="Big news",
        source="Reuters",
        description="A description",
        url="https://example.com/1",
    )
    assert art.title == "Big news"
    assert art.source == "Reuters"
    assert art.description == "A description"
    assert art.url == "https://example.com/1"


def test_news_result_defaults():
    result = NewsResult(success=True, topic="us_politics")
    assert result.success is True
    assert result.topic == "us_politics"
    assert result.articles == []
    assert result.error is None


def test_news_result_failure():
    result = NewsResult(success=False, topic="ipl", error="429 rate limit")
    assert result.success is False
    assert result.error == "429 rate limit"
    assert result.articles == []


# --- BriefingData ---


def _empty_news(topic: str) -> NewsResult:
    return NewsResult(success=True, topic=topic)


def test_briefing_data_fields():
    now = datetime(2026, 5, 23, 6, 30, tzinfo=timezone.utc)
    data = BriefingData(
        generated_at=now,
        email_result=EmailResult(success=True),
        stocks_result=StocksResult(success=True),
        market_result=MarketResult(success=True),
        top_headlines={
            "us": _empty_news("United States"),
            "in": _empty_news("India"),
        },
        topics={
            "inflation": _empty_news("inflation"),
            "anthropic": _empty_news("anthropic"),
        },
    )
    assert data.generated_at == now
    assert data.email_result.success is True
    assert data.top_headlines["us"].topic == "United States"
    assert data.top_headlines["in"].topic == "India"
    assert data.topics["inflation"].topic == "inflation"
    assert data.topics["anthropic"].topic == "anthropic"


def test_briefing_data_dicts_are_independent_between_instances():
    """No accidental shared mutable defaults via the dict fields."""
    now = datetime(2026, 5, 23, tzinfo=timezone.utc)
    a = BriefingData(
        generated_at=now,
        email_result=EmailResult(success=True),
        stocks_result=StocksResult(success=True),
        market_result=MarketResult(success=True),
        top_headlines={},
        topics={},
    )
    b = BriefingData(
        generated_at=now,
        email_result=EmailResult(success=True),
        stocks_result=StocksResult(success=True),
        market_result=MarketResult(success=True),
        top_headlines={},
        topics={},
    )
    a.topics["x"] = _empty_news("x")
    assert b.topics == {}


# --- __repr__ smoke checks ---


@pytest.mark.parametrize(
    "obj,expected_class",
    [
        (EmailItem(sender="a", subject="b", date="c", snippet="d"), "EmailItem"),
        (EmailResult(success=True), "EmailResult"),
        (
            PositionData(
                ticker="AAPL", current_price=1.0, prev_close=1.0, change_pct=0.0, direction="▲"
            ),
            "PositionData",
        ),
        (StocksResult(success=False, error="oops"), "StocksResult"),
        (
            IndexData(name="x", symbol="y", current_price=1.0, change_pct=0.0, direction="▲"),
            "IndexData",
        ),
        (MarketResult(success=True), "MarketResult"),
        (ArticleData(title="t", source="s", description="d", url="u"), "ArticleData"),
        (NewsResult(success=True, topic="ipl"), "NewsResult"),
    ],
)
def test_repr_contains_class_name(obj, expected_class):
    """Each dataclass should produce a __repr__ that includes its class name."""
    r = repr(obj)
    assert expected_class in r
