# CLAUDE.md — Daily Briefing Agent

## Project overview
This is a Python-based automated daily briefing system that runs on macOS via launchd.
It gathers data from five sources, summarizes everything using the Anthropic Claude API,
and delivers an HTML report by email every morning.

## Absolute rules (never violate these)
- Never hardcode API keys, passwords, or secrets anywhere in source code
- Always load secrets from environment variables via python-dotenv
- Every public function must have a docstring and type hints
- Every module must have a corresponding test file in tests/
- Never commit token.json, .env, gmail_oauth_credentials.json, or any file in reports/ or logs/
- All dates/times use UTC internally; convert to local only for display
- Use Python 3.11+ features where appropriate

## Architecture
- `src/agents/` — one file per data domain (email, stocks, market, news, sports)
- `src/orchestrator.py` — coordinates all agents, calls Claude API, sends report
- `src/report_builder.py` — HTML template and formatting logic
- `src/config.py` — all configuration constants and env var loading
- `tests/` — mirrors src/ structure, uses pytest + pytest-mock
- `.claude/specs/` — living specification documents
- `scripts/` — shell helpers (setup, install launchd, etc.)

## Code style
- Follow PEP 8 strictly
- Max line length: 100 characters
- Use dataclasses or TypedDict for structured return values — never return raw dicts
- Prefer explicit error handling with custom exceptions over bare try/except
- Log using Python's logging module (never print in production code)
- All agent functions return a dataclass result object with a `success: bool` field

## Git workflow
- Branch naming: `feat/`, `fix/`, `chore/`, `test/` prefixes
- Commit messages follow Conventional Commits (feat:, fix:, chore:, test:, docs:)
- Never commit directly to main
- Every feature branch must have passing tests before merge

## Testing requirements
- Unit tests mock all external API calls (no real network calls in tests)
- Minimum 80% coverage required
- Use pytest fixtures for shared setup
- Test both success paths and failure/error paths for every agent

## Claude Code workflow instructions
When implementing a spec task:
1. Read the relevant spec file in .claude/specs/ first
2. Write the test file BEFORE the implementation (TDD)
3. Implement to make tests pass
4. Run `pytest tests/` and confirm all pass before marking task done
5. Never skip steps or combine tasks without explicit instruction
