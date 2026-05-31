"""Tests for src/agents/email_agent.py — Gmail fetch + auth/refresh paths."""
import logging
from unittest.mock import MagicMock

import pytest
from googleapiclient.errors import HttpError

from src.agents.email_agent import fetch_recent_emails, get_gmail_service
from src.exceptions import GmailAuthError


# --- helpers -----------------------------------------------------------------


def _message_payload(msg_id, sender, subject, date, snippet):
    """Shape of a Gmail messages.get() response (metadata format)."""
    return {
        "id": msg_id,
        "snippet": snippet,
        "payload": {
            "headers": [
                {"name": "From", "value": sender},
                {"name": "Subject", "value": subject},
                {"name": "Date", "value": date},
            ],
        },
    }


def _build_mock_service(messages):
    """Build a mocked Gmail service. ``messages`` is a list of get-response dicts."""
    service = MagicMock()
    list_chain = service.users.return_value.messages.return_value.list
    list_chain.return_value.execute.return_value = {
        "messages": [{"id": m["id"]} for m in messages]
    }

    by_id = {m["id"]: m for m in messages}

    def get_side_effect(userId, id, **kwargs):  # noqa: A002 — Gmail uses `id`
        inner = MagicMock()
        inner.execute.return_value = by_id[id]
        return inner

    service.users.return_value.messages.return_value.get.side_effect = get_side_effect
    return service


# --- fetch_recent_emails: happy path -----------------------------------------


def test_happy_path_returns_three_emails(mocker):
    messages = [
        _message_payload("m1", "a@x.com", "Subj A",
                         "Mon, 23 May 2026 10:00:00 +0000", "Body A"),
        _message_payload("m2", "b@x.com", "Subj B",
                         "Mon, 23 May 2026 11:00:00 +0000", "Body B"),
        _message_payload("m3", "c@x.com", "Subj C",
                         "Mon, 23 May 2026 12:00:00 +0000", "Body C"),
    ]
    service = _build_mock_service(messages)
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    result = fetch_recent_emails()

    assert result.success is True
    assert len(result.emails) == 3
    assert result.emails[0].sender == "a@x.com"
    assert result.emails[0].subject == "Subj A"
    assert result.emails[0].snippet == "Body A"
    assert result.emails[2].sender == "c@x.com"
    assert result.error is None


def test_default_max_results_is_50(mocker):
    service = _build_mock_service([])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    fetch_recent_emails()

    list_call = service.users.return_value.messages.return_value.list
    assert list_call.call_args.kwargs.get("maxResults") == 50


def test_max_results_kwarg_propagates(mocker):
    service = _build_mock_service([])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    fetch_recent_emails(max_results=10)

    list_call = service.users.return_value.messages.return_value.list
    assert list_call.call_args.kwargs.get("maxResults") == 10


# --- fetch_recent_emails: query shape ---------------------------------------


def test_query_excludes_promotions_and_social(mocker):
    service = _build_mock_service([])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    fetch_recent_emails()

    list_call = service.users.return_value.messages.return_value.list
    q = list_call.call_args.kwargs.get("q", "")
    assert "-category:promotions" in q
    assert "-category:social" in q


def test_query_uses_after_yyyymmdd_format(mocker):
    import re

    service = _build_mock_service([])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    fetch_recent_emails()

    list_call = service.users.return_value.messages.return_value.list
    q = list_call.call_args.kwargs.get("q", "")
    assert re.search(r"after:\d{4}/\d{2}/\d{2}", q), f"q missing after:YYYY/MM/DD — got {q!r}"


# --- fetch_recent_emails: failure paths --------------------------------------


def test_http_error_returns_success_false(mocker):
    service = MagicMock()
    resp = MagicMock()
    resp.status = 500
    resp.reason = "Server error"
    err = HttpError(resp, b'{"error": "boom"}')
    service.users.return_value.messages.return_value.list.return_value.execute.side_effect = err
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    result = fetch_recent_emails()

    assert result.success is False
    assert result.error is not None
    assert result.error != ""
    assert result.emails == []


def test_empty_inbox_returns_success_with_empty_list(mocker):
    service = MagicMock()
    service.users.return_value.messages.return_value.list.return_value.execute.return_value = {}
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    result = fetch_recent_emails()

    assert result.success is True
    assert result.emails == []
    assert result.error is None


def test_auth_failure_returns_success_false(mocker):
    """If get_gmail_service raises, fetch must trap and return a failure result."""
    mocker.patch(
        "src.agents.email_agent.get_gmail_service",
        side_effect=GmailAuthError("token missing"),
    )

    result = fetch_recent_emails()

    assert result.success is False
    assert "token missing" in result.error


# --- snippet truncation ------------------------------------------------------


def test_missing_header_yields_empty_string(mocker):
    """A message missing the Subject header should produce subject=''. """
    msg = {
        "id": "m1",
        "snippet": "hi",
        "payload": {
            "headers": [
                {"name": "From", "value": "a@x.com"},
                {"name": "Date", "value": "Mon, 23 May 2026 10:00:00 +0000"},
                # no Subject header
            ],
        },
    }
    service = _build_mock_service([msg])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    result = fetch_recent_emails()

    assert result.emails[0].subject == ""
    assert result.emails[0].sender == "a@x.com"


def test_snippet_truncated_to_300_chars(mocker):
    long_snippet = "x" * 500
    msg = _message_payload("m1", "a@x.com", "s",
                           "Mon, 23 May 2026 10:00:00 +0000", long_snippet)
    service = _build_mock_service([msg])
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    result = fetch_recent_emails()

    assert len(result.emails[0].snippet) <= 300


# --- logging -----------------------------------------------------------------


def test_logs_count_at_info_level(mocker, caplog):
    messages = [
        _message_payload(f"m{i}", "a@x.com", "s",
                         "Mon, 23 May 2026 10:00:00 +0000", "snip")
        for i in range(3)
    ]
    service = _build_mock_service(messages)
    mocker.patch("src.agents.email_agent.get_gmail_service", return_value=service)

    caplog.set_level(logging.INFO, logger="src.agents.email_agent")
    fetch_recent_emails()

    info_lines = [r.getMessage() for r in caplog.records if r.levelname == "INFO"]
    assert any("3" in line for line in info_lines), f"no INFO log mentioning count: {info_lines}"


# --- get_gmail_service -------------------------------------------------------


def test_get_gmail_service_raises_when_token_missing(mocker):
    mocker.patch("src.agents.email_agent.os.path.exists", return_value=False)

    with pytest.raises(GmailAuthError):
        get_gmail_service()


def test_get_gmail_service_refreshes_expired_token(mocker):
    creds = MagicMock()
    creds.expired = True
    creds.refresh_token = "refresh-tok"
    creds.valid = True  # post-refresh
    creds.to_json.return_value = '{"token": "new"}'

    mocker.patch("src.agents.email_agent.os.path.exists", return_value=True)
    mocker.patch(
        "src.agents.email_agent.Credentials.from_authorized_user_file",
        return_value=creds,
    )
    mocker.patch("src.agents.email_agent.Request")
    build_mock = mocker.patch("src.agents.email_agent.build", return_value=MagicMock())
    open_mock = mocker.patch("builtins.open", mocker.mock_open())

    get_gmail_service()

    creds.refresh.assert_called_once()
    open_mock.assert_called()  # token written back
    build_mock.assert_called_once()


def test_get_gmail_service_returns_built_service_when_valid(mocker):
    creds = MagicMock()
    creds.expired = False
    creds.valid = True

    mocker.patch("src.agents.email_agent.os.path.exists", return_value=True)
    mocker.patch(
        "src.agents.email_agent.Credentials.from_authorized_user_file",
        return_value=creds,
    )
    service_stub = MagicMock(name="gmail-service")
    build_mock = mocker.patch("src.agents.email_agent.build", return_value=service_stub)

    out = get_gmail_service()

    assert out is service_stub
    creds.refresh.assert_not_called()
    build_mock.assert_called_once_with("gmail", "v1", credentials=creds)


def test_get_gmail_service_raises_when_creds_invalid_after_load(mocker):
    creds = MagicMock()
    creds.expired = False
    creds.valid = False  # invalid and not refreshable

    mocker.patch("src.agents.email_agent.os.path.exists", return_value=True)
    mocker.patch(
        "src.agents.email_agent.Credentials.from_authorized_user_file",
        return_value=creds,
    )

    with pytest.raises(GmailAuthError):
        get_gmail_service()
