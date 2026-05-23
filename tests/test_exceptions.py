"""Tests for src/exceptions.py — inheritance chain and raise/catch behavior."""
import pytest

from src.exceptions import (
    BriefingAgentError,
    GmailAuthError,
    NewsAPIError,
    OrchestratorError,
)


def test_base_inherits_from_exception():
    assert issubclass(BriefingAgentError, Exception)


@pytest.mark.parametrize(
    "subclass",
    [GmailAuthError, NewsAPIError, OrchestratorError],
)
def test_subclass_inherits_from_base(subclass):
    assert issubclass(subclass, BriefingAgentError)
    assert issubclass(subclass, Exception)


def test_base_is_raisable():
    with pytest.raises(BriefingAgentError):
        raise BriefingAgentError("boom")


@pytest.mark.parametrize(
    "subclass",
    [GmailAuthError, NewsAPIError, OrchestratorError],
)
def test_subclass_caught_by_base(subclass):
    """Catching the base must catch any subclass."""
    with pytest.raises(BriefingAgentError):
        raise subclass("test")


def test_subclasses_are_distinct():
    assert GmailAuthError is not NewsAPIError
    assert NewsAPIError is not OrchestratorError
    assert GmailAuthError is not OrchestratorError


def test_exception_message_preserved():
    err = NewsAPIError("rate limited")
    assert str(err) == "rate limited"


def test_base_does_not_catch_unrelated_exceptions():
    """ValueError is not a BriefingAgentError."""
    with pytest.raises(ValueError):
        try:
            raise ValueError("nope")
        except BriefingAgentError:
            pytest.fail("BriefingAgentError should not catch ValueError")
