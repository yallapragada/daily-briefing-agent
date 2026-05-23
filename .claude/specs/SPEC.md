# Daily Briefing Agent — Master Specification

**Version:** 1.0  
**Status:** Approved for implementation  
**Last updated:** 2025-05-23

---

## 1. Product vision

A fully automated personal intelligence briefing system that runs on macOS each morning
and delivers a single, beautifully formatted HTML email summarizing five data domains:
email, portfolio performance, market conditions, political news, and sports. The system
must be reliable enough to run unattended, gracefully handle partial failures, and be
easy to extend with new data sources.

---

## 2. User stories

| ID  | As a user, I want to...                                             | So that...                                         |
|-----|---------------------------------------------------------------------|----------------------------------------------------|
| U01 | Receive a daily email every morning by 7 AM                         | I start the day informed without manual effort     |
| U02 | See my inbox summarized with priority ranking                       | I know which emails need action today              |
| U03 | See yesterday's stock/ETF performance with % change                 | I can track portfolio health at a glance           |
| U04 | See news headlines related to companies I own                       | I understand why prices moved                      |
| U05 | See macro market indicators (S&P, VIX, bonds, oil)                 | I have market context before checking my accounts  |
| U06 | See a summary of major US and India political events                | I stay informed on relevant political developments |
| U07 | See sports news for my four teams/sports                            | I know results and key storylines                  |
| U08 | Still receive a report even if one data source fails                | Partial failure doesn't kill the whole briefing    |
| U09 | Open the report on mobile and have it render correctly              | I can read it on my phone if needed                |
| U10 | Find a local HTML copy of every past report                         | I can revisit reports later                        |

---

## 3. Functional requirements

### 3.1 Email agent (FR-EMAIL)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-E-01   | Authenticate with Gmail using OAuth 2.0; token must be cached and auto-refreshed | Must     |
| FR-E-02   | Fetch all emails received in the last 24 hours                                 | Must     |
| FR-E-03   | Exclude emails in Promotions and Social categories                             | Must     |
| FR-E-04   | For each email, capture: sender, subject, date, and body snippet (≤300 chars)  | Must     |
| FR-E-05   | Return a maximum of 50 emails to avoid token overflow                          | Must     |
| FR-E-06   | Return structured `EmailResult` dataclass with `emails: list[EmailItem]`       | Must     |
| FR-E-07   | If Gmail API is unavailable, return `EmailResult(success=False, error=...)`   | Must     |
| FR-E-08   | Log number of emails fetched at INFO level                                     | Should   |

### 3.2 Stocks agent (FR-STOCK)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-S-01   | Accept a list of ticker symbols from config                                    | Must     |
| FR-S-02   | For each ticker, fetch current price, previous close, and % change (1 day)    | Must     |
| FR-S-03   | For each ticker, fetch up to 3 recent news headlines from yfinance             | Must     |
| FR-S-04   | Return a `StocksResult` with `positions: list[PositionData]` and `news: list[str]` | Must |
| FR-S-05   | Handle individual ticker failures gracefully — skip the ticker, log a warning  | Must     |
| FR-S-06   | News items must include ticker label: "[AAPL] Headline text"                   | Should   |
| FR-S-07   | Deduplicate news headlines across tickers                                      | Should   |

### 3.3 Market agent (FR-MKT)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-M-01   | Fetch daily performance for: S&P 500, Nasdaq, Dow, Russell 2000, 10Y Treasury, VIX, Gold, Crude Oil, USD/INR | Must |
| FR-M-02   | Show direction indicator (▲/▼) and % change for each index                    | Must     |
| FR-M-03   | Return a `MarketResult` with `indices: list[IndexData]`                       | Must     |
| FR-M-04   | If any single index fails, include it with an "unavailable" marker             | Must     |

### 3.4 News agent (FR-NEWS)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-N-01   | Use NewsAPI `/v2/everything` endpoint with 24-hour time window                 | Must     |
| FR-N-02   | Fetch US politics news (query: congress, white house, senate, policy)          | Must     |
| FR-N-03   | Fetch India politics news (query: india government, modi, parliament)          | Must     |
| FR-N-04   | Fetch sports news for each of: Washington Commanders, MSU Spartans, India cricket, IPL | Must |
| FR-N-05   | Return up to 6 articles per query with title, source name, and description     | Must     |
| FR-N-06   | Each news fetch returns a `NewsResult` with `articles: list[ArticleData]`      | Must     |
| FR-N-07   | Rate-limit awareness: total NewsAPI calls must not exceed 20 per run           | Must     |
| FR-N-08   | If NewsAPI returns empty results, return a result with `articles=[]`           | Must     |

### 3.5 Report builder (FR-RPT)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-R-01   | Generate a single-page HTML document with all five sections                    | Must     |
| FR-R-02   | Include a "Key Takeaways" box at the top (5 bullet points, generated by Claude) | Must    |
| FR-R-03   | Each section has a visually distinct colored header bar                        | Must     |
| FR-R-04   | Report must render correctly on mobile (responsive CSS, min-width 320px)       | Must     |
| FR-R-05   | Save report as `reports/briefing_YYYY-MM-DD.html` in project root             | Must     |
| FR-R-06   | Send report via Gmail SMTP with HTML email body                                | Must     |
| FR-R-07   | If email send fails, log the error and continue (report is still saved)        | Must     |
| FR-R-08   | Include report generation timestamp in email footer                            | Should   |
| FR-R-09   | Failed sections display a visible error card rather than empty content         | Must     |

### 3.6 Orchestrator (FR-ORC)

| ID        | Requirement                                                                    | Priority |
|-----------|--------------------------------------------------------------------------------|----------|
| FR-O-01   | Run all five data agents sequentially, collecting results                      | Must     |
| FR-O-02   | Bundle all results into a single structured prompt for Claude API              | Must     |
| FR-O-03   | Call Claude API (model: claude-sonnet-4-20250514, max_tokens: 4096)           | Must     |
| FR-O-04   | Parse Claude's HTML response and pass to report builder                        | Must     |
| FR-O-05   | Total runtime must complete in under 3 minutes on normal network              | Should   |
| FR-O-06   | Log start time, end time, and each agent's success/failure status              | Must     |
| FR-O-07   | Exit with code 0 on success, code 1 on critical failure                        | Must     |

---

## 4. Non-functional requirements

| ID    | Requirement                                                              |
|-------|--------------------------------------------------------------------------|
| NF-01 | All secrets loaded from environment variables; never from source code    |
| NF-02 | Python 3.11 minimum                                                      |
| NF-03 | All dependencies pinned in requirements.txt                              |
| NF-04 | Unit test coverage ≥ 80% (enforced by pytest-cov)                       |
| NF-05 | The system must not crash when any single agent fails                    |
| NF-06 | Gmail OAuth token must persist across runs without re-authorization      |
| NF-07 | Logs written to logs/briefing.log with rotation (max 7 days)            |
| NF-08 | All logging uses Python's standard logging module, not print()           |
| NF-09 | macOS launchd plist provided and documented for scheduling               |
| NF-10 | README provides complete setup instructions from scratch                 |

---

## 5. Data models

```python
# All in src/models.py

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

@dataclass
class EmailItem:
    sender: str
    subject: str
    date: str
    snippet: str

@dataclass
class EmailResult:
    success: bool
    emails: list[EmailItem] = field(default_factory=list)
    error: Optional[str] = None

@dataclass
class PositionData:
    ticker: str
    current_price: float
    prev_close: float
    change_pct: float
    direction: str  # "▲" or "▼"

@dataclass
class StocksResult:
    success: bool
    positions: list[PositionData] = field(default_factory=list)
    news: list[str] = field(default_factory=list)
    error: Optional[str] = None

@dataclass
class IndexData:
    name: str
    symbol: str
    current_price: float
    change_pct: float
    direction: str
    available: bool = True

@dataclass
class MarketResult:
    success: bool
    indices: list[IndexData] = field(default_factory=list)
    error: Optional[str] = None

@dataclass
class ArticleData:
    title: str
    source: str
    description: str
    url: str

@dataclass
class NewsResult:
    success: bool
    topic: str
    articles: list[ArticleData] = field(default_factory=list)
    error: Optional[str] = None

@dataclass
class BriefingData:
    """Complete bundle passed to Claude for summarization."""
    generated_at: datetime
    email_result: EmailResult
    stocks_result: StocksResult
    market_result: MarketResult
    us_politics_result: NewsResult
    india_politics_result: NewsResult
    commanders_result: NewsResult
    msu_result: NewsResult
    india_cricket_result: NewsResult
    ipl_result: NewsResult
```

---

## 6. Configuration

All in `src/config.py`. Loaded from `.env` at startup.

```python
# Required environment variables
ANTHROPIC_API_KEY: str        # Anthropic API key
NEWS_API_KEY: str             # NewsAPI.org key
GMAIL_SENDER: str             # Gmail address used to send report
GMAIL_APP_PASSWORD: str       # Gmail App Password for SMTP
REPORT_RECIPIENT: str         # Email address to send report to

# Optional with defaults
CLAUDE_MODEL: str = "claude-sonnet-4-20250514"
CLAUDE_MAX_TOKENS: int = 4096
EMAIL_MAX_RESULTS: int = 50
NEWS_MAX_ARTICLES: int = 6
LOG_LEVEL: str = "INFO"
REPORT_RUN_HOUR: int = 6      # For documentation; actual scheduling via launchd

# Portfolio — comma-separated list in .env
# PORTFOLIO_TICKERS=AAPL,MSFT,VOO,QQQ,VTI
PORTFOLIO_TICKERS: list[str]  # parsed from env var

# News queries — hardcoded defaults, overridable
NEWS_QUERIES = {
    "us_politics": "US Congress White House Senate policy legislation",
    "india_politics": "India government Modi parliament BJP opposition",
    "commanders": "Washington Commanders NFL football",
    "msu": "Michigan State Spartans basketball football MSU",
    "india_cricket": "India cricket team Test ODI T20 BCCI",
    "ipl": "IPL Indian Premier League cricket 2025",
}
```

---

## 7. File and folder structure

```
daily-briefing-agent/
├── CLAUDE.md                    # Claude Code instructions (project memory)
├── README.md                    # Human setup guide
├── requirements.txt             # Pinned dependencies
├── .env.example                 # Template for .env (committed; .env is not)
├── .gitignore
├── pytest.ini                   # Test config + coverage settings
│
├── src/
│   ├── __init__.py
│   ├── config.py                # Env var loading + constants
│   ├── models.py                # All dataclasses
│   ├── orchestrator.py          # Main entry point
│   ├── report_builder.py        # HTML generation + email send
│   ├── prompt_builder.py        # Builds Claude API prompt from BriefingData
│   └── agents/
│       ├── __init__.py
│       ├── email_agent.py       # Gmail OAuth + fetch
│       ├── stocks_agent.py      # yfinance prices + news
│       ├── market_agent.py      # Index performance
│       └── news_agent.py        # NewsAPI politics + sports
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py              # Shared fixtures
│   ├── test_email_agent.py
│   ├── test_stocks_agent.py
│   ├── test_market_agent.py
│   ├── test_news_agent.py
│   ├── test_report_builder.py
│   ├── test_prompt_builder.py
│   └── test_orchestrator.py
│
├── scripts/
│   ├── setup.sh                 # One-command dev setup
│   ├── authorize_gmail.py       # One-time Gmail OAuth flow
│   └── install_launchd.sh       # Installs and loads the plist
│
├── launchd/
│   └── com.dailybriefing.plist  # macOS scheduler config
│
└── .claude/
    ├── specs/
    │   ├── SPEC.md              # This file (master spec)
    │   └── TASKS.md             # Implementation task list
    └── steering/
        ├── product.md           # Product goals and constraints
        └── tech.md              # Tech stack decisions
```

---

## 8. Claude prompt design

The orchestrator builds a single prompt from all `BriefingData` fields.
The prompt instructs Claude to:

1. Return only valid, complete HTML — no markdown fences, no prose outside HTML
2. Include a `<head>` with embedded responsive CSS
3. Use a white/light-grey background with five colored section headers:
   - Email → indigo (#4F46E5)
   - Portfolio → green (#059669)
   - Markets → blue (#2563EB)
   - Politics → amber (#D97706)
   - Sports → red (#DC2626)
4. Include a "Key Takeaways" box at the top with exactly 5 bullet points
5. Use bullet points inside each section for readability
6. Show failed sections as a styled error card (red border, grey background)
7. Include a footer with: "Generated by Daily Briefing Agent on {datetime} UTC"

The prompt must include explicit failure indicators so Claude can generate
appropriate error cards for any agent that returned `success=False`.

---

## 9. Error handling strategy

```
Agent failure    → Return result dataclass with success=False, error=message
                   Log at WARNING level
                   Orchestrator continues with remaining agents
                   Failed section renders as error card in report

Claude API fail  → Log at ERROR level
                   Raise OrchestratorError
                   Script exits with code 1

Email send fail  → Log at ERROR level
                   Report is still saved to disk
                   Script exits with code 0 (report exists)

Total failure    → Log at CRITICAL level
                   Script exits with code 1
```

Custom exceptions in `src/exceptions.py`:
- `BriefingAgentError` (base)
- `GmailAuthError(BriefingAgentError)`
- `NewsAPIError(BriefingAgentError)`
- `OrchestratorError(BriefingAgentError)`

---

## 10. Testing strategy

Each agent test file must cover:

1. **Happy path** — mock returns valid data, assert result fields are correct
2. **API failure** — mock raises an exception, assert `success=False` and `error` is set
3. **Empty results** — mock returns empty list/dict, assert graceful handling
4. **Data parsing** — assert % change calculation, direction indicator, deduplication

`conftest.py` provides shared fixtures:
- `mock_gmail_service` — pre-built Mock of the Gmail API client
- `mock_yfinance_ticker` — Mock Ticker with `.history()` returning a DataFrame
- `mock_newsapi_response` — dict matching NewsAPI JSON structure
- `mock_anthropic_client` — Mock with `.messages.create()` returning fake HTML

Coverage target: 80% minimum, enforced in `pytest.ini`:
```ini
[pytest]
testpaths = tests
addopts = --cov=src --cov-report=term-missing --cov-fail-under=80
```

---

## 11. Dependencies (requirements.txt)

```
anthropic==0.40.0
google-auth==2.37.0
google-auth-oauthlib==1.2.1
google-auth-httplib2==0.2.0
google-api-python-client==2.154.0
yfinance==0.2.51
requests==2.32.3
python-dotenv==1.0.1
pytest==8.3.4
pytest-mock==3.14.0
pytest-cov==6.0.0
```

---

## 12. Acceptance criteria

The implementation is complete when:

- [ ] `python -m src.orchestrator` runs end-to-end and produces a valid HTML report
- [ ] The HTML report is emailed to the configured recipient
- [ ] All five sections appear in the report (or show error cards if a source failed)
- [ ] `pytest tests/` passes with ≥ 80% coverage
- [ ] `scripts/install_launchd.sh` sets up the 6:30 AM daily schedule
- [ ] A manual `launchctl start com.dailybriefing` triggers a real run successfully
- [ ] README.md documents the full setup flow from clone to first report
