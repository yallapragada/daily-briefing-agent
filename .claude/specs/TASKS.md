# TASKS.md — Implementation Task List

**Spec reference:** `.claude/specs/SPEC.md`  
**Workflow:** Complete each task fully (tests passing) before starting the next.  
**Claude Code instruction:** Read SPEC.md before starting any task. Write tests first.

---

## Phase 0 — Project scaffolding

### TASK-001: Create project structure
- Create all directories: `src/`, `src/agents/`, `tests/`, `scripts/`, `launchd/`, `.claude/specs/`, `.claude/steering/`
- Create empty `__init__.py` in `src/` and `src/agents/` and `tests/`
- Create `pytest.ini` with content from SPEC section 10
- Create `.env.example` listing all required env vars with placeholder values
- Create `requirements.txt` with exact versions from SPEC section 11
- **No tests needed for this task**

### TASK-002: Create src/models.py
- Implement all dataclasses exactly as defined in SPEC section 5
- Add `__repr__` to each dataclass for clean logging
- Write `tests/test_models.py` that instantiates each dataclass and asserts field defaults

### TASK-003: Create src/config.py
- Load all env vars from SPEC section 6 using `python-dotenv`
- Parse `PORTFOLIO_TICKERS` from comma-separated string to `list[str]`
- Raise a clear `EnvironmentError` at startup if any required var is missing
- Write `tests/test_config.py` that mocks env vars and tests parsing + error cases

### TASK-004: Create src/exceptions.py
- Define `BriefingAgentError`, `GmailAuthError`, `NewsAPIError`, `OrchestratorError`
- All inherit correctly from base
- Write `tests/test_exceptions.py` to assert inheritance chain

---

## Phase 1 — Agents

### TASK-005: Create src/agents/email_agent.py
**Spec refs:** FR-E-01 through FR-E-08

- Implement `get_gmail_service()` — handles token caching and OAuth refresh
- Implement `fetch_recent_emails(max_results: int = 50) -> EmailResult`
- Gmail query must exclude Promotions and Social categories
- Time window: last 24 hours using `after:YYYY/MM/DD` query syntax
- Return `EmailResult` with list of `EmailItem` dataclasses
- On any exception, return `EmailResult(success=False, error=str(e))`
- Log count of fetched emails at INFO level

**Tests — tests/test_email_agent.py:**
- [ ] Happy path: mock Gmail API returns 3 messages → assert `result.success=True`, `len(result.emails)==3`
- [ ] API error: mock raises `HttpError` → assert `result.success=False`, `result.error` is set
- [ ] Empty inbox: mock returns no messages → assert `result.emails==[]`, `result.success=True`
- [ ] Token refresh: mock expired token → assert refresh is called

### TASK-006: Create src/agents/stocks_agent.py
**Spec refs:** FR-S-01 through FR-S-07

- Implement `fetch_stock_data(tickers: list[str]) -> StocksResult`
- For each ticker: call `yf.Ticker(t).history(period='2d')` for price data
- Calculate `change_pct = (curr - prev) / prev * 100`
- Set `direction = "▲" if change_pct >= 0 else "▼"`
- Fetch news via `yf.Ticker(t).news` — take up to 3 items, extract title
- Format news as `"[TICKER] headline"`; deduplicate by exact title match
- Skip and log WARNING on per-ticker failure; continue to next
- Return `StocksResult(success=True)` even if some tickers fail

**Tests — tests/test_stocks_agent.py:**
- [ ] Happy path: 2 tickers, mock returns valid DataFrame → assert positions and % change
- [ ] Single ticker failure: one mock raises exception → assert that ticker skipped, other succeeds
- [ ] Direction indicator: negative change → assert `"▼"` in result
- [ ] News deduplication: same headline from 2 tickers → appears only once
- [ ] All tickers fail: assert `success=True` with empty positions (not a crash)

### TASK-007: Create src/agents/market_agent.py
**Spec refs:** FR-M-01 through FR-M-04

- Implement `fetch_market_data() -> MarketResult`
- Use the index map from SPEC section 6 (config.py can hold this)
- For each index: compute change_pct and direction
- If a single index fails: include `IndexData(available=False)` in result
- Return `MarketResult(success=True)` always unless all indices fail

**Tests — tests/test_market_agent.py:**
- [ ] Happy path: all indices return data → assert 9 IndexData items
- [ ] One index unavailable: mock raises error for VIX → assert `available=False` for VIX only
- [ ] VIX and Gold both fail → other 7 still present

### TASK-008: Create src/agents/news_agent.py
**Spec refs:** FR-N-01 through FR-N-09

- Implement `fetch_top_headlines(selector: dict[str, str], max_articles: int = 10) -> NewsResult`
  - `selector` carries the per-locale params (e.g. `{"label": "...", "country": "us"}` or
    `{"label": "...", "sources": "the-times-of-india,the-hindu"}`)
  - `label` is popped and used as `NewsResult.topic`; everything else is passed verbatim to
    `/v2/top-headlines` as query params alongside `pageSize=<max_articles>`
- Implement `fetch_news(query: str, topic: str, max_articles: int = 6) -> NewsResult`
  - Calls NewsAPI `/v2/everything` with `from` = 3 days ago (Developer-tier 24h delay
    workaround — see FR-N-04), `sortBy=relevancy`
  - Used by `fetch_all_topics` below (one call per item in `NEWS_TOPICS`)
- Map response articles to `ArticleData` dataclasses
- Implement `fetch_all_top_headlines() -> dict[str, NewsResult]` keyed by the short code
  in `TOP_HEADLINES_SOURCES` ("us", "in") — one call per entry
- Implement `fetch_all_topics() -> dict[str, NewsResult]` keyed by topic slug
  (e.g. "wall_street" for the query "wall street") — one call per entry in `NEWS_TOPICS`
- Total API calls per run = `len(TOP_HEADLINES_SOURCES) + len(NEWS_TOPICS)`; current
  default = 2 + 8 = 10 (FR-N-07 cap is 20)
- On `requests` exception or non-200 response: return `NewsResult(success=False, ...)`
- On empty results: return `NewsResult(success=True, articles=[])`

**Tests — tests/test_news_agent.py:**
- [ ] `fetch_top_headlines` happy path: mock returns 3 articles → ArticleData fields populated
- [ ] `fetch_top_headlines` with `country` selector: request includes `country=us`, `pageSize=10`, no `sources`
- [ ] `fetch_top_headlines` with `sources` selector: request includes `sources=…`, `pageSize=10`, no `country`
- [ ] `fetch_news` happy path: mock returns 3 articles → ArticleData fields populated
- [ ] `fetch_news`: request goes to `/v2/everything` with `from=…`, `sortBy=relevancy`, `pageSize=6`
- [ ] API error (connection refused): `success=False`
- [ ] HTTP 429: `success=False`, error mentions rate limit
- [ ] Empty results: `success=True`, `articles==[]`
- [ ] `fetch_all_top_headlines`: dict keyed by country code; one call per entry
- [ ] `fetch_all_topics`: dict keyed by topic slug (snake_case); one call per entry
- [ ] Total API calls in `fetch_all_top_headlines() + fetch_all_topics()` ≤ 20

---

## Phase 2 — Prompt and report builder

### TASK-009: Create src/prompt_builder.py

- Implement `build_prompt(data: BriefingData) -> str`
- Serialize each result into a human-readable text block
- Include clear section delimiters (`=== SECTION: EMAIL ===`)
- For any `success=False` result, include: `[DATA UNAVAILABLE: {error}]`
- Reference the HTML formatting requirements from SPEC section 8
- The prompt must be deterministic — same input always produces same output

**Tests — tests/test_prompt_builder.py:**
- [ ] All agents successful: assert all section headers present in output
- [ ] One agent failed: assert `[DATA UNAVAILABLE]` marker present for that section
- [ ] Email items formatted: assert sender + subject appear in prompt

### TASK-010: Create src/report_builder.py

- Implement `save_report(html: str, date_str: str) -> Path`
  - Saves to `reports/briefing_{date_str}.html`, creating dirs if needed
- Implement `send_email_report(html: str, date_str: str, config: Config) -> bool`
  - Uses `smtplib.SMTP_SSL('smtp.gmail.com', 465)`
  - Returns `True` on success, `False` on failure (does not raise)
  - Logs error details at ERROR level on failure

**Tests — tests/test_report_builder.py:**
- [ ] save_report: assert file exists at expected path after call
- [ ] send_email_report success: mock SMTP, assert login + sendmail called
- [ ] send_email_report failure: mock SMTP raises exception → assert returns `False`, no exception raised

---

## Phase 3 — Orchestrator

### TASK-011: Create src/orchestrator.py

- Implement `run_briefing() -> int` (returns exit code)
- Setup logging to file (`logs/briefing.log`) with 7-day rotation
- Call all agents, collect into `BriefingData`
- Log each agent's success/failure status at INFO/WARNING level
- Call `build_prompt()` then Anthropic API
- Parse response: extract `.content[0].text`
- Call `save_report()` then `send_email_report()`
- Log total runtime
- Return 0 on success, 1 on `OrchestratorError`
- `if __name__ == "__main__": sys.exit(run_briefing())`

**Tests — tests/test_orchestrator.py:**
- [ ] Full happy path: all agents mocked → assert save and send called, returns 0
- [ ] One agent fails: orchestrator continues, report still generated, returns 0
- [ ] Claude API fails: assert `OrchestratorError` logged, returns 1
- [ ] Email send fails: assert report still saved, returns 0

---

## Phase 4 — Scripts and deployment

### TASK-012: Create scripts/authorize_gmail.py
- Standalone script (not imported by anything else) that runs the OAuth flow interactively
- Prints clear instructions before opening browser
- Confirms success by printing the email address authorized
- No tests needed

### TASK-013: Create scripts/setup.sh
- Creates `venv/`, installs requirements, creates `reports/` and `logs/` dirs
- Prints next-step instructions (authorize Gmail, fill .env)
- No tests needed

### TASK-014: Create launchd/com.dailybriefing.plist and scripts/install_launchd.sh
- plist runs `venv/bin/python3 -m src.orchestrator` at 6:30 AM daily
- plist uses absolute paths with `$HOME` expanded by the install script
- install script: copies plist to `~/Library/LaunchAgents/`, runs `launchctl load`
- No tests needed

### TASK-015: Write README.md
Sections required:
1. Overview (what it does, screenshot placeholder)
2. Prerequisites (Python 3.11+, API keys needed and where to get them)
3. Setup (clone → setup.sh → fill .env → authorize_gmail.py → test run)
4. Configuration (all env vars explained, how to add tickers)
5. Scheduling (install_launchd.sh, how to change run time)
6. Troubleshooting (common errors + fixes)
7. Architecture (brief description of each module)
- No tests needed

---

## Phase 5 — Integration and acceptance

### TASK-016: Integration test (manual)
- Run `python -m src.orchestrator` with real credentials
- Confirm HTML report saved in `reports/`
- Confirm email received
- Confirm all five sections present
- Run `pytest tests/ --cov=src` and confirm ≥ 80% coverage
- Mark each acceptance criterion in SPEC section 12 as complete

### TASK-017: Final review pass
- Run through SPEC section 12 acceptance criteria checklist
- Verify `.gitignore` covers all secrets and generated files
- Verify `requirements.txt` versions match what's installed
- Create git tag `v1.0.0`
- Push all branches, open and merge final PR to main

---

## Task status tracking

| Task | Description                  | Status      |
|------|------------------------------|-------------|
| 001  | Project scaffolding          | ✅ Done       |
| 002  | models.py                    | ✅ Done       |
| 003  | config.py                    | ✅ Done       |
| 004  | exceptions.py                | ✅ Done       |
| 005  | email_agent.py               | ✅ Done       |
| 006  | stocks_agent.py              | ✅ Done       |
| 007  | market_agent.py              | ✅ Done       |
| 008  | news_agent.py                | ✅ Done       |
| 009  | prompt_builder.py            | ✅ Done       |
| 010  | report_builder.py            | ✅ Done       |
| 011  | orchestrator.py              | ✅ Done       |
| 012  | authorize_gmail.py           | ✅ Done       |
| 013  | setup.sh                     | ✅ Done       |
| 014  | launchd plist + install      | ✅ Done       |
| 015  | README.md                    | ✅ Done       |
| 016  | Integration test             | ⏳ Pending manual run (needs real credentials) |
| 017  | Final review                 | ✅ Local steps done (push deferred to user) |
