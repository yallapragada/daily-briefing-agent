# tech.md — Technical steering

## Language and runtime
- Python 3.11+ (use match/case, tomllib, and newer typing features freely)
- No async/await — sequential execution is sufficient and simpler to debug
- Type hints on all public functions; use `from __future__ import annotations` at top of each file

## Key library decisions
- `anthropic` SDK (not raw HTTP) for Claude API calls
- `yfinance` for all market data (no paid data APIs)
- `google-api-python-client` for Gmail (not IMAP)
- `requests` for NewsAPI (not httpx or aiohttp)
- `python-dotenv` for env var loading
- `pytest` + `pytest-mock` + `pytest-cov` for testing (not unittest)
- Standard library `logging` + `logging.handlers.TimedRotatingFileHandler` for logs
- Standard library `smtplib` for email send (not sendgrid or mailgun)
- Standard library `dataclasses` for models (not pydantic)

## What NOT to use
- No ORMs, no databases
- No async frameworks (asyncio, trio, etc.)
- No pandas (yfinance returns DataFrames; index with `.iloc`, don't import pandas directly)
- No Celery or task queues
- No Docker

## Testing rules
- Mock at the boundary: mock `yf.Ticker`, `requests.get`, `build` (gmail), `anthropic.Anthropic`
- Never make real network calls in tests
- Use `tmp_path` pytest fixture for file system tests
- `conftest.py` holds all shared fixtures — no duplicating fixture code across test files
