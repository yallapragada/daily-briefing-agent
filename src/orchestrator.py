"""Daily briefing orchestrator — the script run by launchd each morning.

Wires the five data agents, the Claude API call, and the report save/send
steps into a single ``run_briefing()`` entrypoint. The exit code follows the
error policy in SPEC §9:

* ``0`` — full success, partial success (an agent failed), or email send
  failed after the report was saved to disk.
* ``1`` — Claude API call failed (no report could be produced) or any
  unhandled exception.
"""
import logging
import logging.handlers
import sys
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from src.agents.email_agent import fetch_recent_emails
from src.agents.market_agent import fetch_market_data
from src.agents.news_agent import fetch_all_news
from src.agents.stocks_agent import fetch_stock_data
from src.config import Config, load_config
from src.exceptions import OrchestratorError
from src.models import BriefingData, NewsResult
from src.prompt_builder import build_prompt
from src.report_builder import save_report, send_email_report


logger = logging.getLogger(__name__)


LOG_DIR: str = "logs"
LOG_FILE: str = "logs/briefing.log"
LOG_RETENTION_DAYS: int = 7


def _setup_logging(level: str) -> None:
    """Configure root logger with a 7-day rotating file handler + console."""
    Path(LOG_DIR).mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level)

    # Idempotent: don't stack duplicate file handlers across repeated calls.
    if any(
        isinstance(h, logging.handlers.TimedRotatingFileHandler) for h in root.handlers
    ):
        return

    file_handler = logging.handlers.TimedRotatingFileHandler(
        LOG_FILE, when="midnight", backupCount=LOG_RETENTION_DAYS, utc=True,
    )
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    root.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
    root.addHandler(console)


def _empty_news(topic: str) -> NewsResult:
    """Fallback used when ``fetch_all_news`` omits a configured topic."""
    return NewsResult(success=False, topic=topic, error="topic not fetched")


def _summarize_results(briefing: BriefingData) -> None:
    """Log each agent's outcome at INFO (success) or WARNING (failure)."""
    pairs = (
        ("email", briefing.email_result),
        ("stocks", briefing.stocks_result),
        ("market", briefing.market_result),
        ("us_politics", briefing.us_politics_result),
        ("india_politics", briefing.india_politics_result),
        ("commanders", briefing.commanders_result),
        ("msu", briefing.msu_result),
        ("india_cricket", briefing.india_cricket_result),
        ("ipl", briefing.ipl_result),
    )
    for name, result in pairs:
        if result.success:
            logger.info("Agent %s: OK", name)
        else:
            logger.warning("Agent %s: FAILED — %s", name, result.error)


def _call_claude(prompt: str, config: Config) -> str:
    """Send ``prompt`` to Claude and return the assistant's text content.

    Raises:
        OrchestratorError: If the API call fails or the response shape is
            not what we expect.
    """
    client = anthropic.Anthropic(api_key=config.anthropic_api_key)
    try:
        message = client.messages.create(
            model=config.claude_model,
            max_tokens=config.claude_max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        logger.error("Claude API call failed: %s", exc, exc_info=True)
        raise OrchestratorError(f"Claude API call failed: {exc}") from exc

    try:
        return message.content[0].text
    except (AttributeError, IndexError, TypeError) as exc:
        logger.error("Claude returned an unexpected response: %s", exc)
        raise OrchestratorError(f"Invalid Claude response: {exc}") from exc


def run_briefing() -> int:
    """Run all agents, ask Claude for HTML, save the report, and email it.

    Returns:
        ``0`` on success or partial success (agent failure or email send
        failure — the saved file on disk is the durable artifact).
        ``1`` on critical failure (Claude API down, unhandled exception).
    """
    started = datetime.now(tz=timezone.utc)
    try:
        config = load_config()
        _setup_logging(config.log_level)
        logger.info("=== Daily Briefing started at %s ===", started.isoformat())

        email_result = fetch_recent_emails(max_results=config.email_max_results)
        stocks_result = fetch_stock_data(config.portfolio_tickers)
        market_result = fetch_market_data()
        news_results = fetch_all_news()

        briefing = BriefingData(
            generated_at=started,
            email_result=email_result,
            stocks_result=stocks_result,
            market_result=market_result,
            us_politics_result=news_results.get(
                "us_politics", _empty_news("us_politics")
            ),
            india_politics_result=news_results.get(
                "india_politics", _empty_news("india_politics")
            ),
            commanders_result=news_results.get(
                "commanders", _empty_news("commanders")
            ),
            msu_result=news_results.get("msu", _empty_news("msu")),
            india_cricket_result=news_results.get(
                "india_cricket", _empty_news("india_cricket")
            ),
            ipl_result=news_results.get("ipl", _empty_news("ipl")),
        )
        _summarize_results(briefing)

        prompt = build_prompt(briefing)
        html = _call_claude(prompt, config)

        date_str = started.strftime("%Y-%m-%d")
        save_report(html, date_str)
        send_email_report(html, date_str, config)

        runtime = (datetime.now(tz=timezone.utc) - started).total_seconds()
        logger.info("=== Daily Briefing finished in %.1fs ===", runtime)
        return 0

    except OrchestratorError as exc:
        logger.error("OrchestratorError: %s", exc)
        return 1
    except Exception as exc:
        logger.critical("Unhandled error in run_briefing: %s", exc, exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(run_briefing())
