"""Tests for src/config.py — env-var loading, defaults, errors, parsing."""
import pytest

from src.config import NEWS_QUERIES, Config, load_config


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


def test_news_queries_has_all_six_topics():
    expected = {"us_politics", "india_politics", "commanders",
                "msu", "india_cricket", "ipl"}
    assert set(NEWS_QUERIES.keys()) == expected


def test_news_queries_values_are_nonempty_strings():
    for topic, query in NEWS_QUERIES.items():
        assert isinstance(query, str), f"{topic} query not a string"
        assert query.strip() != "", f"{topic} query is empty"
