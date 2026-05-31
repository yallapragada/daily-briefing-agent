"""Tests for src/prompt_builder.py — deterministic Claude prompt assembly."""
from datetime import datetime, timezone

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
from src.prompt_builder import build_prompt


# --- helpers ---------------------------------------------------------------


def _ok_news(topic: str) -> NewsResult:
    return NewsResult(
        success=True,
        topic=topic,
        articles=[
            ArticleData(
                title=f"{topic} headline",
                source="Reuters",
                description=f"{topic} description text",
                url=f"https://example.com/{topic}",
            ),
        ],
    )


def _briefing(**overrides) -> BriefingData:
    defaults = {
        "generated_at": datetime(2026, 5, 23, 6, 30, tzinfo=timezone.utc),
        "email_result": EmailResult(
            success=True,
            emails=[
                EmailItem(
                    sender="alice@example.com",
                    subject="Hello world",
                    date="Mon, 23 May 2026 06:00:00 +0000",
                    snippet="Snippet text",
                ),
            ],
        ),
        "stocks_result": StocksResult(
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
            news=["[AAPL] Big move on earnings"],
        ),
        "market_result": MarketResult(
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
        ),
        "top_headlines": {
            "us": _ok_news("United States"),
            "in": _ok_news("India"),
        },
        "topics": {
            "inflation": _ok_news("inflation"),
            "wall_street": _ok_news("wall_street"),
            "anthropic": _ok_news("anthropic"),
            "economy": _ok_news("economy"),
            "jobs_report": _ok_news("jobs_report"),
            "fairfax_county": _ok_news("fairfax_county"),
            "loudoun_county": _ok_news("loudoun_county"),
            "vizag": _ok_news("vizag"),
        },
    }
    defaults.update(overrides)
    return BriefingData(**defaults)


# --- spec case 1: all agents successful → all section headers present -----


def test_all_section_headers_present_when_all_succeed():
    prompt = build_prompt(_briefing())

    assert "=== SECTION: EMAIL ===" in prompt
    assert "=== SECTION: PORTFOLIO ===" in prompt
    assert "=== SECTION: MARKETS ===" in prompt
    assert "=== SECTION: TOP HEADLINES ===" in prompt
    assert "=== SECTION: TOPICS ===" in prompt


# --- spec case 2: one agent failed → [DATA UNAVAILABLE] marker present ---


def test_failed_email_agent_marked_data_unavailable():
    prompt = build_prompt(
        _briefing(email_result=EmailResult(success=False, error="auth expired"))
    )

    assert "[DATA UNAVAILABLE: auth expired]" in prompt


# --- spec case 3: email items formatted with sender + subject ------------


def test_email_items_formatted_with_sender_and_subject():
    prompt = build_prompt(_briefing())

    assert "alice@example.com" in prompt
    assert "Hello world" in prompt


# --- additional coverage --------------------------------------------------


def test_build_prompt_is_deterministic():
    """Same BriefingData → identical prompt string. No clock/random sources."""
    b = _briefing()

    assert build_prompt(b) == build_prompt(b)


def test_html_formatting_instructions_include_all_five_spec_colors():
    """SPEC §8 colors must reach Claude verbatim."""
    prompt = build_prompt(_briefing())

    for color in ("#4F46E5", "#059669", "#2563EB", "#D97706", "#DC2626"):
        assert color in prompt, f"missing color {color}"


def test_key_takeaways_instruction_present():
    prompt = build_prompt(_briefing())

    assert "Key Takeaways" in prompt
    assert "5" in prompt  # exactly 5 bullets


def test_footer_generated_at_rendered():
    b = _briefing(generated_at=datetime(2026, 5, 23, 6, 30, 45, tzinfo=timezone.utc))
    prompt = build_prompt(b)

    assert "2026-05-23 06:30:45" in prompt


def test_country_and_topic_labels_appear_in_prompt():
    prompt = build_prompt(_briefing())

    # Top Headlines sub-block headings come from NewsResult.topic (human-readable label)
    for label in ("United States", "India"):
        assert label in prompt, f"missing top-headlines label {label!r}"
    # Topics sub-block headings use the slug
    for slug in (
        "inflation",
        "wall_street",
        "anthropic",
        "economy",
        "jobs_report",
        "fairfax_county",
        "loudoun_county",
        "vizag",
    ):
        assert slug in prompt, f"missing topic slug {slug!r}"


def test_failed_topic_shows_marker():
    topics = {"inflation": NewsResult(success=False, topic="inflation", error="HTTP 429")}
    prompt = build_prompt(_briefing(topics=topics))

    assert "[DATA UNAVAILABLE: HTTP 429]" in prompt


def test_failed_topic_with_no_error_message_still_marked():
    topics = {"vizag": NewsResult(success=False, topic="vizag", error=None)}
    prompt = build_prompt(_briefing(topics=topics))

    assert "[DATA UNAVAILABLE:" in prompt


def test_failed_top_headline_country_shows_marker():
    top_headlines = {
        "us": NewsResult(success=False, topic="United States", error="HTTP 500"),
        "in": NewsResult(success=True, topic="India", articles=[]),
    }
    prompt = build_prompt(_briefing(top_headlines=top_headlines))

    assert "[DATA UNAVAILABLE: HTTP 500]" in prompt


def test_unavailable_index_renders_inline_marker():
    market = MarketResult(
        success=True,
        indices=[
            IndexData(
                name="VIX", symbol="^VIX",
                current_price=0.0, change_pct=0.0,
                direction="▼", available=False,
            ),
            IndexData(
                name="S&P 500", symbol="^GSPC",
                current_price=5000.0, change_pct=0.5,
                direction="▲", available=True,
            ),
        ],
    )
    prompt = build_prompt(_briefing(market_result=market))

    assert "VIX" in prompt
    assert "S&P 500" in prompt
    assert "[DATA UNAVAILABLE]" in prompt


def test_failed_stocks_result_marked():
    failed = StocksResult(success=False, error="all tickers down")
    prompt = build_prompt(_briefing(stocks_result=failed))

    assert "[DATA UNAVAILABLE: all tickers down]" in prompt


def test_failed_market_result_marked():
    failed = MarketResult(success=False, error="yfinance unreachable")
    prompt = build_prompt(_briefing(market_result=failed))

    assert "[DATA UNAVAILABLE: yfinance unreachable]" in prompt


def test_empty_email_inbox_renders_explicit_message():
    prompt = build_prompt(
        _briefing(email_result=EmailResult(success=True, emails=[]))
    )

    # Section still appears; some indicator that the inbox was empty (not a crash).
    assert "=== SECTION: EMAIL ===" in prompt
    assert "no emails" in prompt.lower() or "0 emails" in prompt.lower()


def test_stocks_position_change_pct_rendered():
    prompt = build_prompt(_briefing())

    assert "AAPL" in prompt
    assert "2.56" in prompt  # change_pct
    assert "▲" in prompt


def test_stocks_news_block_rendered():
    prompt = build_prompt(_briefing())

    assert "[AAPL] Big move on earnings" in prompt


def test_empty_stocks_positions_renders_explicit_message():
    empty = StocksResult(success=True, positions=[], news=[])
    prompt = build_prompt(_briefing(stocks_result=empty))

    assert "=== SECTION: PORTFOLIO ===" in prompt
    assert "no positions" in prompt.lower()


def test_empty_top_headlines_dict_renders_fallback():
    """If TOP_HEADLINES_COUNTRIES were configured to {}, prompt should still parse."""
    prompt = build_prompt(_briefing(top_headlines={}))

    assert "=== SECTION: TOP HEADLINES ===" in prompt
    assert "no top-headlines configured" in prompt


def test_empty_topics_dict_renders_fallback():
    """Same for NEWS_TOPICS being an empty list."""
    prompt = build_prompt(_briefing(topics={}))

    assert "=== SECTION: TOPICS ===" in prompt
    assert "no topics configured" in prompt


def test_empty_topic_renders_explicit_message():
    topics = {"vizag": NewsResult(success=True, topic="vizag", articles=[])}
    prompt = build_prompt(_briefing(topics=topics))

    assert "vizag" in prompt
    assert "no articles" in prompt.lower()


def test_repeated_calls_produce_identical_output():
    """Idempotency: 10 calls on the same data → identical strings."""
    b = _briefing()
    first = build_prompt(b)
    for _ in range(10):
        assert build_prompt(b) == first
