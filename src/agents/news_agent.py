"""News agent — top headlines per country and topic-keyword searches.

Two distinct NewsAPI endpoints are used:

* ``/v2/top-headlines`` — one call per country in
  :data:`src.config.TOP_HEADLINES_COUNTRIES`, returning up to
  :data:`src.config.TOP_HEADLINES_PAGE_SIZE` items.
* ``/v2/everything`` — one call per query in :data:`src.config.NEWS_TOPICS`,
  24-hour window, ``sortBy=relevancy``, capped at ``max_articles`` items.

Per FR-N-07 the combined call count must stay ≤ 20 per run. Any failure
path — missing API key, request exception, non-200 status, malformed JSON —
converts to ``NewsResult(success=False, ...)`` so the orchestrator can
render an error card without crashing.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from src.config import (
    NEWS_TOPICS,
    TOP_HEADLINES_PAGE_SIZE,
    TOP_HEADLINES_SOURCES,
)
from src.models import ArticleData, NewsResult


logger = logging.getLogger(__name__)


NEWS_API_BASE: str = "https://newsapi.org/v2"
TOP_HEADLINES_ENDPOINT: str = f"{NEWS_API_BASE}/top-headlines"
EVERYTHING_ENDPOINT: str = f"{NEWS_API_BASE}/everything"
NEWS_API_KEY_ENV: str = "NEWS_API_KEY"
REQUEST_TIMEOUT_SECONDS: int = 15
TOPIC_PAGE_SIZE: int = 6
# NewsAPI Developer-tier delays article indexing by ~24h, so a 24h window
# returns 0 articles on free plans. 3 days gives reliable coverage while
# still being "recent enough" for a daily briefing.
TOPIC_LOOKBACK_DAYS: int = 3


def _slugify(topic: str) -> str:
    """Convert a topic query string to a snake_case dict key."""
    return topic.replace(" ", "_")


def _article_from_json(item: dict[str, Any]) -> ArticleData:
    """Map a NewsAPI article dict to an :class:`ArticleData`."""
    source = item.get("source")
    source_name = source.get("name", "") if isinstance(source, dict) else ""
    return ArticleData(
        title=item.get("title") or "",
        source=source_name or "",
        description=item.get("description") or "",
        url=item.get("url") or "",
    )


def _request(
    endpoint: str,
    params: dict[str, str],
    topic_label: str,
    max_articles: int,
) -> NewsResult:
    """Shared NewsAPI request + response-decoding logic."""
    api_key = os.environ.get(NEWS_API_KEY_ENV)
    if not api_key:
        msg = f"{NEWS_API_KEY_ENV} not set"
        logger.warning("News [%s]: %s", topic_label, msg)
        return NewsResult(success=False, topic=topic_label, error=msg)

    try:
        resp = requests.get(
            endpoint,
            params=params,
            headers={"X-Api-Key": api_key},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.warning("NewsAPI request failed for %s: %s", topic_label, exc)
        return NewsResult(success=False, topic=topic_label, error=str(exc))

    if resp.status_code == 429:
        logger.warning("NewsAPI rate limited for %s", topic_label)
        return NewsResult(
            success=False, topic=topic_label, error="rate limited (HTTP 429)"
        )

    if resp.status_code != 200:
        logger.warning(
            "NewsAPI %s returned HTTP %d", topic_label, resp.status_code
        )
        return NewsResult(
            success=False, topic=topic_label, error=f"HTTP {resp.status_code}"
        )

    try:
        payload = resp.json()
    except ValueError as exc:
        logger.warning("NewsAPI %s returned invalid JSON: %s", topic_label, exc)
        return NewsResult(
            success=False, topic=topic_label, error=f"invalid JSON: {exc}"
        )

    raw = payload.get("articles") or []
    articles = [_article_from_json(item) for item in raw[:max_articles]]
    logger.info("News [%s]: %d articles", topic_label, len(articles))
    return NewsResult(success=True, topic=topic_label, articles=articles)


def fetch_top_headlines(
    selector: dict[str, str],
    max_articles: int = TOP_HEADLINES_PAGE_SIZE,
) -> NewsResult:
    """Fetch top headlines for a single locale.

    Args:
        selector: A dict carrying a ``label`` (human-readable name echoed
            back as ``NewsResult.topic``) plus any extra params passed
            verbatim to ``/v2/top-headlines``. The selector style varies by
            locale because NewsAPI free-tier doesn't return articles for
            every country code — e.g. US uses ``{"country": "us"}`` while
            India uses ``{"sources": "the-times-of-india,the-hindu"}``.
        max_articles: Page size cap; default 10 per FR-N-03.
    """
    # Pop the label so it never leaks into the outbound query string.
    params = {k: v for k, v in selector.items() if k != "label"}
    label = selector.get("label", "")
    params["pageSize"] = str(max_articles)
    return _request(TOP_HEADLINES_ENDPOINT, params, label, max_articles)


def fetch_news(query: str, topic: str, max_articles: int = TOPIC_PAGE_SIZE) -> NewsResult:
    """Fetch up to ``max_articles`` recent articles matching ``query``.

    Uses ``/v2/everything`` with a 3-day ``from`` window (Developer-tier
    24h-delay workaround) and ``sortBy=relevancy``. ``topic`` is the dict-key
    the caller will use to store the result and is echoed back as
    ``NewsResult.topic``.
    """
    since = (
        datetime.now(tz=timezone.utc) - timedelta(days=TOPIC_LOOKBACK_DAYS)
    ).strftime("%Y-%m-%dT%H:%M:%S")
    params = {
        "q": query,
        "from": since,
        "sortBy": "relevancy",
        "pageSize": str(max_articles),
        "language": "en",
    }
    return _request(EVERYTHING_ENDPOINT, params, topic, max_articles)


def fetch_all_top_headlines() -> dict[str, NewsResult]:
    """Fetch top headlines for every entry in :data:`TOP_HEADLINES_SOURCES`.

    Returns a dict keyed by the short code (e.g. ``"us"``, ``"in"``); the
    value's ``topic`` field is the human-readable label from the selector.
    """
    return {
        code: fetch_top_headlines(selector)
        for code, selector in TOP_HEADLINES_SOURCES.items()
    }


def fetch_all_topics() -> dict[str, NewsResult]:
    """Fetch one ``/v2/everything`` result per entry in :data:`NEWS_TOPICS`.

    Returns a dict keyed by the topic slug (snake_case form of the query).
    The original query string is passed to NewsAPI as-is.
    """
    return {
        _slugify(query): fetch_news(query, _slugify(query))
        for query in NEWS_TOPICS
    }
