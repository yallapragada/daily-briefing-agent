"""Custom exception hierarchy for the daily briefing agent.

All recoverable, project-specific failures should inherit from
:class:`BriefingAgentError` so the orchestrator can distinguish them from
unexpected runtime errors.
"""


class BriefingAgentError(Exception):
    """Base exception for all daily briefing failures."""


class GmailAuthError(BriefingAgentError):
    """Raised when Gmail OAuth or SMTP authentication fails."""


class NewsAPIError(BriefingAgentError):
    """Raised when a NewsAPI request fails or returns a non-200 response."""


class OrchestratorError(BriefingAgentError):
    """Raised when the orchestrator cannot produce a report."""
