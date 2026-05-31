"""Tests for src/config.py — env-var loading, defaults, errors, parsing."""
import pytest

from src.config import (
    NEWS_TOPICS,
    TOP_HEADLINES_PAGE_SIZE,
    TOP_HEADLINES_SOURCES,
    Config,
    load_config,
)


REQUIRED_ENV = {
    "ANTHROPIC_API_KEY": "sk-test",
    "NEWS_API_KEY": "news-test",
    "GMAIL_SENDER": "sender@example.com",
    "GMAIL_APP_PASSWORD": "app pass",
    "REPORT_RECIPIENT": "recipient@example.com",
    "PORTFOLIO_TICKERS": "AAPL,MSFT,VOO",
}

OPTIONAL_VARS = (
    "CLAUDE_MODEL",
    "CLAUDE_MAX_TOKENS",
    "EMAIL_MAX_RESULTS",
    "NEWS_MAX_ARTICLES",
    "LOG_LEVEL",
    "REPORT_RUN_HOUR",
)


@pytest.fixture
def env(monkeypatch, mocker):
    """Neutralize load_dotenv and clear any pre-existing env vars."""
    mocker.patch("src.config.load_dotenv")
    for key in list(REQUIRED_ENV.keys()) + list(OPTIONAL_VARS):
        monkeypatch.delenv(key, raising=False)
    return monkeypatch


def _set_required(env):
    for k, v in REQUIRED_ENV.items():
        env.setenv(k, v)


def test_load_config_happy_path(env):
    _set_required(env)
    cfg = load_config()
    assert isinstance(cfg, Config)
    assert cfg.anthropic_api_key == "sk-test"
    assert cfg.news_api_key == "news-test"
    assert cfg.gmail_sender == "sender@example.com"
    assert cfg.gmail_app_password == "app pass"
    assert cfg.report_recipient == "recipient@example.com"
    assert cfg.portfolio_tickers == ["AAPL", "MSFT", "VOO"]


def test_defaults_applied_when_optionals_missing(env):
    _set_required(env)
    cfg = load_config()
    assert cfg.claude_model == "claude-sonnet-4-20250514"
    assert cfg.claude_max_tokens == 4096
    assert cfg.email_max_results == 50
    assert cfg.news_max_articles == 6
    assert cfg.log_level == "INFO"
    assert cfg.report_run_hour == 6


def test_optional_overrides_applied(env):
    _set_required(env)
    env.setenv("CLAUDE_MODEL", "claude-opus-4-test")
    env.setenv("CLAUDE_MAX_TOKENS", "8000")
    env.setenv("EMAIL_MAX_RESULTS", "20")
    env.setenv("NEWS_MAX_ARTICLES", "3")
    env.setenv("LOG_LEVEL", "DEBUG")
    env.setenv("REPORT_RUN_HOUR", "7")
    cfg = load_config()
    assert cfg.claude_model == "claude-opus-4-test"
    assert cfg.claude_max_tokens == 8000
    assert cfg.email_max_results == 20
    assert cfg.news_max_articles == 3
    assert cfg.log_level == "DEBUG"
    assert cfg.report_run_hour == 7


@pytest.mark.parametrize("missing_var", list(REQUIRED_ENV.keys()))
def test_missing_required_var_raises(env, missing_var):
    for k, v in REQUIRED_ENV.items():
        if k != missing_var:
            env.setenv(k, v)
    with pytest.raises(EnvironmentError) as excinfo:
        load_config()
    assert missing_var in str(excinfo.value)


def test_missing_multiple_required_vars_listed_together(env):
    env.setenv("ANTHROPIC_API_KEY", "sk-test")
    with pytest.raises(EnvironmentError) as excinfo:
        load_config()
    msg = str(excinfo.value)
    for name in ("NEWS_API_KEY", "GMAIL_SENDER", "GMAIL_APP_PASSWORD",
                 "REPORT_RECIPIENT", "PORTFOLIO_TICKERS"):
        assert name in msg


def test_portfolio_tickers_strip_whitespace(env):
    _set_required(env)
    env.setenv("PORTFOLIO_TICKERS", " AAPL , MSFT , VOO ")
    cfg = load_config()
    assert cfg.portfolio_tickers == ["AAPL", "MSFT", "VOO"]


def test_portfolio_tickers_drops_empty_entries(env):
    _set_required(env)
    env.setenv("PORTFOLIO_TICKERS", "AAPL,,MSFT,")
    cfg = load_config()
    assert cfg.portfolio_tickers == ["AAPL", "MSFT"]


def test_portfolio_tickers_uppercased(env):
    _set_required(env)
    env.setenv("PORTFOLIO_TICKERS", "aapl,Msft")
    cfg = load_config()
    assert cfg.portfolio_tickers == ["AAPL", "MSFT"]


def test_invalid_int_override_raises(env):
    _set_required(env)
    env.setenv("CLAUDE_MAX_TOKENS", "not-a-number")
    with pytest.raises(EnvironmentError) as excinfo:
        load_config()
    assert "CLAUDE_MAX_TOKENS" in str(excinfo.value)


def test_load_dotenv_called(env, mocker):
    """load_config must invoke load_dotenv so a local .env is picked up."""
    _set_required(env)
    # Re-patch to track calls (the fixture already patched it).
    spy = mocker.patch("src.config.load_dotenv")
    load_config()
    assert spy.call_count == 1


def test_top_headlines_sources_keys_are_short_codes():
    """Keys are stable short codes used as BriefingData.top_headlines dict keys."""
    expected = {"us", "in"}
    assert set(TOP_HEADLINES_SOURCES.keys()) == expected


def test_top_headlines_sources_each_carry_a_label():
    for code, selector in TOP_HEADLINES_SOURCES.items():
        assert isinstance(selector, dict), f"{code} selector is not a dict"
        assert "label" in selector, f"{code} missing 'label'"
        assert selector["label"].strip() != ""


def test_top_headlines_sources_each_carry_a_query_param():
    """Every selector must have at least one NewsAPI param besides 'label'."""
    for code, selector in TOP_HEADLINES_SOURCES.items():
        param_keys = set(selector.keys()) - {"label"}
        assert param_keys, f"{code} selector has no NewsAPI params"


def test_us_uses_country_selector():
    assert TOP_HEADLINES_SOURCES["us"].get("country") == "us"


def test_india_uses_sources_selector_not_country():
    """Workaround for NewsAPI free-tier `country=in` returning 0 articles."""
    selector = TOP_HEADLINES_SOURCES["in"]
    assert "country" not in selector, "country=in returns 0 articles on free tier"
    assert "sources" in selector
    assert selector["sources"].strip() != ""


def test_top_headlines_page_size_is_ten():
    """FR-N-03."""
    assert TOP_HEADLINES_PAGE_SIZE == 10


def test_news_topics_includes_all_requested_keywords():
    """FR-N-04 default list — order is the report order, so check both presence and order."""
    assert NEWS_TOPICS == [
        "inflation",
        "wall street",
        "anthropic",
        "economy",
        "jobs report",
        "fairfax county",
        "loudoun county",
        "vizag",
    ]


def test_total_news_calls_under_rate_cap():
    """FR-N-07: total NewsAPI calls per run must be ≤ 20."""
    assert len(TOP_HEADLINES_SOURCES) + len(NEWS_TOPICS) <= 20
