"""News agent — fetches political and sports headlines from NewsAPI.org.

One HTTP call per topic via ``/v2/everything``; per FR-N-07 total calls per
run must not exceed 20, and :func:`fetch_all_news` makes exactly 6 (one for
each topic in :data:`src.config.NEWS_QUERIES`).

Any failure path — missing key, connection error, non-200 status, malformed
JSON — converts to ``NewsResult(success=False, ...)`` so the orchestrator
can render an error card without crashing.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from src.config import NEWS_QUERIES
from src.models import ArticleData, NewsResult


logger = logging.getLogger(__name__)


NEWS_API_ENDPOINT: str = "https://newsapi.org/v2/everything"
NEWS_API_KEY_ENV: str = "NEWS_API_KEY"
REQUEST_TIMEOUT_SECONDS: int = 15


def _build_params(query: str, max_articles: int, now: datetime) -> dict[str, str]:
    """Build /v2/everything query params (24h window, relevancy sort)."""
    since = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
    return {
        "q": query,
        "from": since,
        "sortBy": "relevancy",
        "pageSize": str(max_articles),
        "language": "en",
    }


def _article_from_json(item: dict[str, Any]) -> ArticleData:
    """Map a NewsAPI article dict into an :class:`ArticleData`."""
    source = item.get("source")
    source_name = source.get("name", "") if isinstance(source, dict) else ""
    return ArticleData(
        title=item.get("title") or "",
        source=source_name or "",
        description=item.get("description") or "",
        url=item.get("url") or "",
    )


def fetch_news(query: str, topic: str, max_articles: int = 6) -> NewsResult:
    """Fetch up to ``max_articles`` recent articles matching ``query``.

    Args:
        query: NewsAPI query string (passed verbatim as ``q``).
        topic: Label echoed back on the returned :class:`NewsResult`.
        max_articles: Cap on articles returned; default 6 per FR-N-05.

    Returns:
        A :class:`NewsResult`. ``success=True`` on HTTP 200 (even when the
        article list is empty); ``False`` for missing API key, request
        errors, non-200 status codes, or invalid JSON.
    """
    api_key = os.environ.get(NEWS_API_KEY_ENV)
    if not api_key:
        msg = f"{NEWS_API_KEY_ENV} not set"
        logger.warning("News [%s]: %s", topic, msg)
        return NewsResult(success=False, topic=topic, error=msg)

    params = _build_params(query, max_articles, datetime.now(tz=timezone.utc))
    headers = {"X-Api-Key": api_key}

    try:
        resp = requests.get(
            NEWS_API_ENDPOINT,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.warning("NewsAPI request failed for %s: %s", topic, exc)
        return NewsResult(success=False, topic=topic, error=str(exc))

    if resp.status_code == 429:
        logger.warning("NewsAPI rate limited for %s", topic)
        return NewsResult(success=False, topic=topic, error="rate limited (HTTP 429)")

    if resp.status_code != 200:
        logger.warning("NewsAPI %s returned HTTP %d", topic, resp.status_code)
        return NewsResult(
            success=False, topic=topic, error=f"HTTP {resp.status_code}"
        )

    try:
        payload = resp.json()
    except ValueError as exc:
        logger.warning("NewsAPI %s returned invalid JSON: %s", topic, exc)
        return NewsResult(
            success=False, topic=topic, error=f"invalid JSON: {exc}"
        )

    raw_articles = payload.get("articles") or []
    articles = [_article_from_json(item) for item in raw_articles[:max_articles]]
    logger.info("News [%s]: %d articles", topic, len(articles))
    return NewsResult(success=True, topic=topic, articles=articles)


def fetch_all_news() -> dict[str, NewsResult]:
    """Fetch news for all six topics in :data:`NEWS_QUERIES`.

    Exactly one API call is made per topic (six total), satisfying FR-N-07.
    Each topic's result is independent: a failure on one does not affect
    the others.
    """
    return {
        topic: fetch_news(query, topic)
        for topic, query in NEWS_QUERIES.items()
    }
