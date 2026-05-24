"""Tests for src/agents/news_agent.py — top-headlines + topic-everything fetches."""
import logging
from unittest.mock import MagicMock

import pytest
import requests

from src.agents.news_agent import (
    fetch_all_top_headlines,
    fetch_all_topics,
    fetch_news,
    fetch_top_headlines,
)
from src.config import NEWS_TOPICS, TOP_HEADLINES_SOURCES


# Selector helpers — used so call sites stay readable.
US_SELECTOR = {"label": "United States", "country": "us"}
IN_SELECTOR = {"label": "India", "sources": "the-times-of-india,the-hindu"}
from src.models import NewsResult


# --- helpers ---------------------------------------------------------------


def _resp(status, json_data=None):
    """Build a mocked requests.Response."""
    r = MagicMock()
    r.status_code = status
    r.json.return_value = json_data if json_data is not None else {"articles": []}
    return r


def _article(title="t", source="Reuters", desc="d", url="https://x"):
    return {
        "source": {"id": None, "name": source},
        "author": None,
        "title": title,
        "description": desc,
        "url": url,
        "urlToImage": None,
        "publishedAt": "2026-05-23T12:00:00Z",
        "content": None,
    }


@pytest.fixture(autouse=True)
def _set_api_key(monkeypatch):
    monkeypatch.setenv("NEWS_API_KEY", "test-key")


# --- fetch_top_headlines: happy path --------------------------------------


def test_top_headlines_happy_path_populates_articles(mocker):
    payload = {
        "status": "ok",
        "totalResults": 3,
        "articles": [
            _article(title="A1", source="Reuters", desc="D1", url="https://r/1"),
            _article(title="A2", source="BBC", desc="D2", url="https://b/2"),
            _article(title="A3", source="AP", desc="D3", url="https://a/3"),
        ],
    }
    mocker.patch("src.agents.news_agent.requests.get", return_value=_resp(200, payload))

    result = fetch_top_headlines(US_SELECTOR)

    assert result.success is True
    assert result.topic == "United States"
    assert len(result.articles) == 3
    assert result.articles[0].title == "A1"
    assert result.articles[0].source == "Reuters"
    assert result.articles[0].url == "https://r/1"
    assert result.error is None


def test_top_headlines_country_selector_passes_country_param(mocker):
    """US case: selector contains 'country' → request sent with country=us."""
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, {"articles": []})
    )

    fetch_top_headlines(US_SELECTOR, max_articles=10)

    call = get_mock.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert "/v2/top-headlines" in url
    params = call.kwargs["params"]
    assert params["country"] == "us"
    assert params["pageSize"] == "10"
    # The 24h `from` filter is meaningless on top-headlines; must NOT be sent.
    assert "from" not in params
    # The 'label' key is for our use only; never leak to NewsAPI.
    assert "label" not in params
    assert call.kwargs["headers"]["X-Api-Key"] == "test-key"


def test_top_headlines_sources_selector_passes_sources_not_country(mocker):
    """India case: selector contains 'sources' → request sent without country=in."""
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, {"articles": []})
    )

    fetch_top_headlines(IN_SELECTOR, max_articles=10)

    params = get_mock.call_args.kwargs["params"]
    assert params["sources"] == "the-times-of-india,the-hindu"
    # Critical: country=in returns 0 articles on the free tier, so it must
    # NOT be sent when a sources= selector is used.
    assert "country" not in params
    assert "label" not in params


def test_top_headlines_default_page_size_is_ten(mocker):
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, {"articles": []})
    )
    fetch_top_headlines(IN_SELECTOR)
    assert get_mock.call_args.kwargs["params"]["pageSize"] == "10"


# --- fetch_news (everything endpoint, reused for topics) ------------------


def test_fetch_news_happy_path_populates_articles(mocker):
    payload = {
        "status": "ok",
        "articles": [
            _article(title="X1", source="Reuters", desc="DX1", url="https://r/x1"),
            _article(title="X2", source="BBC", desc="DX2", url="https://b/x2"),
            _article(title="X3", source="AP", desc="DX3", url="https://a/x3"),
        ],
    }
    mocker.patch("src.agents.news_agent.requests.get", return_value=_resp(200, payload))

    result = fetch_news("inflation", "inflation")

    assert result.success is True
    assert result.topic == "inflation"
    assert len(result.articles) == 3
    assert result.articles[0].title == "X1"


def test_fetch_news_uses_everything_endpoint_with_24h_and_relevancy(mocker):
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, {"articles": []})
    )

    fetch_news("wall street", "wall_street", max_articles=6)

    call = get_mock.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert "/v2/everything" in url
    params = call.kwargs["params"]
    assert params["q"] == "wall street"
    assert params["sortBy"] == "relevancy"
    assert params["pageSize"] == "6"
    assert "from" in params  # 3-day window (Developer-tier 24h-delay workaround)


# --- failure paths (shared between both call types) -----------------------


def test_connection_error_returns_success_false(mocker, caplog):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        side_effect=requests.ConnectionError("connection refused"),
    )
    caplog.set_level(logging.WARNING, logger="src.agents.news_agent")

    result = fetch_top_headlines(US_SELECTOR)

    assert result.success is False
    assert result.topic == "United States"
    assert "refused" in result.error
    assert result.articles == []


def test_http_429_returns_failure_with_rate_limit_error(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(429, {"status": "error", "code": "rateLimited"}),
    )

    result = fetch_news("vizag", "vizag")

    assert result.success is False
    assert "rate" in result.error.lower()


def test_non_200_non_429_returns_failure_with_status(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(500, {"status": "error"})
    )

    result = fetch_top_headlines(IN_SELECTOR)

    assert result.success is False
    assert "500" in result.error


def test_empty_results_returns_success_with_empty_articles(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"status": "ok", "articles": []}),
    )

    result = fetch_news("anthropic", "anthropic")

    assert result.success is True
    assert result.articles == []
    assert result.error is None


def test_missing_api_key_returns_failure(mocker, monkeypatch):
    monkeypatch.delenv("NEWS_API_KEY", raising=False)
    get_mock = mocker.patch("src.agents.news_agent.requests.get")

    result = fetch_top_headlines(US_SELECTOR)

    assert result.success is False
    assert "NEWS_API_KEY" in result.error
    get_mock.assert_not_called()


def test_invalid_json_returns_failure(mocker):
    bad = MagicMock()
    bad.status_code = 200
    bad.json.side_effect = ValueError("not JSON")
    mocker.patch("src.agents.news_agent.requests.get", return_value=bad)

    result = fetch_news("economy", "economy")

    assert result.success is False
    assert "JSON" in result.error


def test_article_with_missing_fields_yields_empty_strings(mocker):
    payload = {"articles": [{"source": {"name": "Reuters"}}]}
    mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, payload)
    )

    result = fetch_top_headlines(US_SELECTOR)

    a = result.articles[0]
    assert a.source == "Reuters"
    assert a.title == ""
    assert a.description == ""
    assert a.url == ""


def test_response_truncated_to_max_articles(mocker):
    too_many = {"articles": [_article(title=f"t{i}") for i in range(20)]}
    mocker.patch(
        "src.agents.news_agent.requests.get", return_value=_resp(200, too_many)
    )

    result = fetch_top_headlines(US_SELECTOR, max_articles=10)
    assert len(result.articles) == 10


# --- fetch_all_top_headlines / fetch_all_topics --------------------------


def test_fetch_all_top_headlines_returns_dict_keyed_by_country_code(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    results = fetch_all_top_headlines()

    assert set(results.keys()) == set(TOP_HEADLINES_SOURCES.keys())
    for code, selector in TOP_HEADLINES_SOURCES.items():
        assert isinstance(results[code], NewsResult)
        assert results[code].topic == selector["label"]


def test_fetch_all_top_headlines_makes_one_call_per_country(mocker):
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    fetch_all_top_headlines()

    assert get_mock.call_count == len(TOP_HEADLINES_SOURCES)


def test_fetch_all_topics_returns_dict_keyed_by_slug(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    results = fetch_all_topics()

    expected_slugs = {topic.replace(" ", "_") for topic in NEWS_TOPICS}
    assert set(results.keys()) == expected_slugs
    for slug, result in results.items():
        assert isinstance(result, NewsResult)
        assert result.topic == slug


def test_fetch_all_topics_passes_original_topic_string_as_query(mocker):
    """Slug is for the dict key only; the actual `q` is the human-readable string."""
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    fetch_all_topics()

    queries = [call.kwargs["params"]["q"] for call in get_mock.call_args_list]
    assert set(queries) == set(NEWS_TOPICS)


def test_fetch_all_topics_makes_one_call_per_topic(mocker):
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )
    fetch_all_topics()
    assert get_mock.call_count == len(NEWS_TOPICS)


def test_total_calls_under_rate_cap(mocker):
    """FR-N-07: 2 + 8 = 10 ≤ 20."""
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    fetch_all_top_headlines()
    fetch_all_topics()

    assert get_mock.call_count == len(TOP_HEADLINES_SOURCES) + len(NEWS_TOPICS)
    assert get_mock.call_count <= 20
