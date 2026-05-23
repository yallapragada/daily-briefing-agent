"""Tests for src/agents/news_agent.py — NewsAPI politics + sports fetch."""
import logging
from unittest.mock import MagicMock

import pytest
import requests

from src.agents.news_agent import fetch_all_news, fetch_news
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
    """Every test runs with NEWS_API_KEY set; individual tests can delenv."""
    monkeypatch.setenv("NEWS_API_KEY", "test-key")


# --- spec case 1: happy path ----------------------------------------------


def test_happy_path_three_articles_populated(mocker):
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

    result = fetch_news("test query", "us_politics")

    assert result.success is True
    assert result.topic == "us_politics"
    assert len(result.articles) == 3
    assert result.articles[0].title == "A1"
    assert result.articles[0].source == "Reuters"
    assert result.articles[0].description == "D1"
    assert result.articles[0].url == "https://r/1"
    assert result.articles[2].source == "AP"
    assert result.error is None


# --- spec case 2: connection refused --------------------------------------


def test_connection_error_returns_success_false(mocker, caplog):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        side_effect=requests.ConnectionError("connection refused"),
    )

    caplog.set_level(logging.WARNING, logger="src.agents.news_agent")
    result = fetch_news("test", "us_politics")

    assert result.success is False
    assert result.topic == "us_politics"
    assert result.error is not None
    assert "refused" in result.error
    assert result.articles == []


# --- spec case 3: HTTP 429 rate limit -------------------------------------


def test_http_429_returns_failure_with_rate_limit_error(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(429, {"status": "error", "code": "rateLimited"}),
    )

    result = fetch_news("test", "ipl")

    assert result.success is False
    assert result.topic == "ipl"
    assert "rate" in result.error.lower()


# --- spec case 4: empty results ------------------------------------------


def test_empty_results_returns_success_with_empty_articles(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"status": "ok", "articles": []}),
    )

    result = fetch_news("test", "commanders")

    assert result.success is True
    assert result.topic == "commanders"
    assert result.articles == []
    assert result.error is None


# --- spec case 5: fetch_all_news returns all 6 topics --------------------


def test_fetch_all_news_returns_dict_with_six_topics(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"status": "ok", "articles": []}),
    )

    results = fetch_all_news()

    expected = {
        "us_politics", "india_politics", "commanders",
        "msu", "india_cricket", "ipl",
    }
    assert set(results.keys()) == expected
    for topic, result in results.items():
        assert isinstance(result, NewsResult)
        assert result.topic == topic


# --- additional coverage --------------------------------------------------


def test_missing_api_key_returns_success_false(mocker, monkeypatch):
    monkeypatch.delenv("NEWS_API_KEY", raising=False)
    get_mock = mocker.patch("src.agents.news_agent.requests.get")

    result = fetch_news("test", "us_politics")

    assert result.success is False
    assert "NEWS_API_KEY" in result.error
    get_mock.assert_not_called()


def test_non_200_non_429_returns_failure_with_status(mocker):
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(500, {"status": "error"}),
    )

    result = fetch_news("test", "us_politics")

    assert result.success is False
    assert "500" in result.error


def test_request_params_and_headers_correct(mocker):
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    fetch_news("congress senate", "us_politics", max_articles=4)

    call = get_mock.call_args
    params = call.kwargs["params"]
    assert params["q"] == "congress senate"
    assert params["sortBy"] == "relevancy"
    assert params["pageSize"] == "4"
    assert "from" in params  # 24h window per FR-N-01
    headers = call.kwargs["headers"]
    assert headers["X-Api-Key"] == "test-key"


def test_fetch_all_news_makes_exactly_six_api_calls(mocker):
    """FR-N-07: one call per topic, no more."""
    get_mock = mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, {"articles": []}),
    )

    fetch_all_news()

    assert get_mock.call_count == 6


def test_response_truncated_to_max_articles(mocker):
    too_many = {
        "status": "ok",
        "articles": [_article(title=f"t{i}") for i in range(10)],
    }
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, too_many),
    )

    result = fetch_news("q", "topic", max_articles=3)

    assert len(result.articles) == 3


def test_invalid_json_returns_failure(mocker):
    bad_resp = MagicMock()
    bad_resp.status_code = 200
    bad_resp.json.side_effect = ValueError("not JSON")
    mocker.patch("src.agents.news_agent.requests.get", return_value=bad_resp)

    result = fetch_news("q", "topic")

    assert result.success is False
    assert "JSON" in result.error


def test_article_with_missing_fields_yields_empty_strings(mocker):
    """An article missing description/title/url shouldn't crash — use empty strings."""
    payload = {
        "articles": [
            {"source": {"name": "Reuters"}},  # only source
        ],
    }
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, payload),
    )

    result = fetch_news("q", "topic")

    assert result.success is True
    assert len(result.articles) == 1
    a = result.articles[0]
    assert a.source == "Reuters"
    assert a.title == ""
    assert a.description == ""
    assert a.url == ""


def test_article_with_non_dict_source_handled(mocker):
    """Defensive: if 'source' is missing or not a dict, source becomes ''."""
    payload = {
        "articles": [
            {"title": "t", "description": "d", "url": "u"},  # no source
        ],
    }
    mocker.patch(
        "src.agents.news_agent.requests.get",
        return_value=_resp(200, payload),
    )

    result = fetch_news("q", "topic")

    assert result.success is True
    assert result.articles[0].source == ""
