"""Configuration loading for the daily briefing agent.

Values come from environment variables (with optional ``.env`` support via
``python-dotenv``). Required variables raise :class:`EnvironmentError` if
absent so the failure surfaces immediately at startup.
"""
import os
from dataclasses import dataclass

from dotenv import load_dotenv


CLAUDE_MODEL_DEFAULT = "claude-sonnet-4-20250514"
CLAUDE_MAX_TOKENS_DEFAULT = 4096
EMAIL_MAX_RESULTS_DEFAULT = 50
NEWS_MAX_ARTICLES_DEFAULT = 6
LOG_LEVEL_DEFAULT = "INFO"
REPORT_RUN_HOUR_DEFAULT = 6


MARKET_INDICES: dict[str, str] = {
    "S&P 500": "^GSPC",
    "Nasdaq": "^IXIC",
    "Dow": "^DJI",
    "Russell 2000": "^RUT",
    "10Y Treasury": "^TNX",
    "VIX": "^VIX",
    "Gold": "GC=F",
    "Crude Oil": "CL=F",
    "USD/INR": "INR=X",
}


NEWS_QUERIES: dict[str, str] = {
    "us_politics": "US Congress White House Senate policy legislation",
    "india_politics": "India government Modi parliament BJP opposition",
    "commanders": "Washington Commanders NFL football",
    "msu": "Michigan State Spartans basketball football MSU",
    "india_cricket": "India cricket team Test ODI T20 BCCI",
    "ipl": "IPL Indian Premier League cricket 2025",
}


_REQUIRED_VARS: tuple[str, ...] = (
    "ANTHROPIC_API_KEY",
    "NEWS_API_KEY",
    "GMAIL_SENDER",
    "GMAIL_APP_PASSWORD",
    "REPORT_RECIPIENT",
    "PORTFOLIO_TICKERS",
)


@dataclass(frozen=True)
class Config:
    """Application configuration sourced from environment variables."""

    anthropic_api_key: str
    news_api_key: str
    gmail_sender: str
    gmail_app_password: str
    report_recipient: str
    portfolio_tickers: list[str]
    claude_model: str = CLAUDE_MODEL_DEFAULT
    claude_max_tokens: int = CLAUDE_MAX_TOKENS_DEFAULT
    email_max_results: int = EMAIL_MAX_RESULTS_DEFAULT
    news_max_articles: int = NEWS_MAX_ARTICLES_DEFAULT
    log_level: str = LOG_LEVEL_DEFAULT
    report_run_hour: int = REPORT_RUN_HOUR_DEFAULT


def _parse_tickers(raw: str) -> list[str]:
    """Parse a comma-separated ticker string into an uppercase, trimmed list."""
    return [t.strip().upper() for t in raw.split(",") if t.strip()]


def _read_int(name: str, default: int) -> int:
    """Read an integer env var, falling back to ``default`` if unset/empty."""
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise EnvironmentError(
            f"Environment variable {name} must be an integer, got: {raw!r}"
        ) from exc


def load_config() -> Config:
    """Load and validate configuration from the environment.

    Calls :func:`load_dotenv` first so values in a local ``.env`` file are
    available (without overriding pre-existing OS env vars). Required
    variables must be set or an :class:`EnvironmentError` is raised listing
    every missing name.

    Returns:
        A frozen :class:`Config` instance.

    Raises:
        EnvironmentError: If any required variable is missing or an integer
            override cannot be parsed.
    """
    load_dotenv()

    missing = [name for name in _REQUIRED_VARS if not os.getenv(name)]
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}. "
            f"See .env.example for the full list."
        )

    return Config(
        anthropic_api_key=os.environ["ANTHROPIC_API_KEY"],
        news_api_key=os.environ["NEWS_API_KEY"],
        gmail_sender=os.environ["GMAIL_SENDER"],
        gmail_app_password=os.environ["GMAIL_APP_PASSWORD"],
        report_recipient=os.environ["REPORT_RECIPIENT"],
        portfolio_tickers=_parse_tickers(os.environ["PORTFOLIO_TICKERS"]),
        claude_model=os.getenv("CLAUDE_MODEL", CLAUDE_MODEL_DEFAULT),
        claude_max_tokens=_read_int("CLAUDE_MAX_TOKENS", CLAUDE_MAX_TOKENS_DEFAULT),
        email_max_results=_read_int("EMAIL_MAX_RESULTS", EMAIL_MAX_RESULTS_DEFAULT),
        news_max_articles=_read_int("NEWS_MAX_ARTICLES", NEWS_MAX_ARTICLES_DEFAULT),
        log_level=os.getenv("LOG_LEVEL", LOG_LEVEL_DEFAULT),
        report_run_hour=_read_int("REPORT_RUN_HOUR", REPORT_RUN_HOUR_DEFAULT),
    )
