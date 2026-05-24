# Daily Briefing Agent

An automated personal intelligence briefing for macOS. Every morning at 6:30 AM
it pulls data from five sources, asks Claude to summarize everything as a
single HTML page, saves a copy to disk, and emails it to you.

## 1. Overview

The agent gathers data from five domains:

- **Email** — your Gmail inbox over the last 24 hours (excluding Promotions /
  Social), summarized with priority ranking.
- **Portfolio** — yesterday's close vs. prior close for every ticker you
  configure, plus a few recent headlines per ticker.
- **Markets** — daily performance for S&P 500, Nasdaq, Dow, Russell 2000,
  10Y Treasury, VIX, Gold, Crude Oil, and USD/INR.
- **Top Headlines** — the top 10 headlines from the US and from India via
  NewsAPI's `/v2/top-headlines` endpoint.
- **Topics** — up to 6 articles per configured topic keyword (default:
  inflation, wall street, anthropic, economy, jobs report, fairfax county,
  loudoun county, vizag) via NewsAPI's `/v2/everything` endpoint with a
  24-hour window.

The five domains are bundled into one prompt; Claude returns a self-contained
HTML page with a "Key Takeaways" box at the top and a colored section header
for each domain. The report is saved to `reports/briefing_YYYY-MM-DD.html` and
emailed via Gmail SMTP. Any single failed data source renders as an error
card rather than killing the whole briefing.

```
[ screenshot placeholder — drop a PNG of a rendered report here ]
```

## 2. Prerequisites

| What | Why | Where |
|------|-----|-------|
| **Python 3.11+** | Required runtime | `brew install python@3.12` |
| **Anthropic API key** | Summarization (Claude) | https://console.anthropic.com/ |
| **NewsAPI key** | Top headlines + topic searches | https://newsapi.org/ (free tier is plenty) |
| **Gmail account** | Both as the data source (read) and the SMTP sender | https://gmail.com |
| **Gmail App Password** | SMTP auth (your regular password won't work with 2FA) | https://myaccount.google.com/apppasswords |
| **Gmail OAuth client (Desktop)** | Read-only inbox access for the email agent | https://console.cloud.google.com/apis/credentials |

You can use one Gmail account for both reading the inbox and sending the
report — `GMAIL_SENDER` and `REPORT_RECIPIENT` in `.env` can be the same
address.

## 3. Setup — clone to first report

Run these commands in order. Replace `~/code/daily-briefing-agent` with
wherever you want to clone the repo.

### 3.1 Clone and bootstrap the dev environment

```bash
git clone <repo-url> ~/code/daily-briefing-agent
cd ~/code/daily-briefing-agent
bash scripts/setup.sh
```

`setup.sh` finds a Python 3.11+ interpreter, creates `./venv`, installs
`requirements.txt`, and creates `reports/` and `logs/`.

### 3.2 Fill in your secrets

```bash
cp .env.example .env
# Open .env in your editor and replace every placeholder.
```

The variables are explained in [§4 Configuration](#4-configuration) below.

### 3.3 Drop the Gmail OAuth client secrets in the project root

In the Google Cloud Console (https://console.cloud.google.com/apis/credentials):

1. Create or select a project.
2. **Enable the Gmail API** for that project.
3. Configure the OAuth consent screen (External + add your own email as a
   test user is fine for a personal account).
4. **Credentials → Create credentials → OAuth client ID**, application type
   **Desktop app**.
5. Download the JSON file. **Save it to the project root as
   `gmail_oauth_credentials.json`**.

```bash
ls gmail_oauth_credentials.json   # must be at the repo root, not in scripts/
```

This file is in `.gitignore` and will never be committed.

### 3.4 Authorize Gmail (one-time, opens a browser)

After the OAuth client file is in place, run:

```bash
venv/bin/python scripts/authorize_gmail.py
```

The script:

1. Verifies `gmail_oauth_credentials.json` exists.
2. Opens your default browser.
3. Asks you to sign in to the Gmail account you want summarized.
4. Asks you to grant the `gmail.readonly` scope.
5. Writes a refresh token to `./token.json` (also gitignored).

When it finishes it prints the email address it authorized. You only need to
run this once — the token auto-refreshes from then on.

### 3.5 Run a test briefing manually

```bash
venv/bin/python -m src.orchestrator
```

This runs the full pipeline end-to-end: all five agents, the Claude call,
save, and email send. If everything works you should see:

- `reports/briefing_YYYY-MM-DD.html` on disk
- An email in `REPORT_RECIPIENT`'s inbox
- A new `logs/briefing.log` entry showing each agent's outcome and total runtime

### 3.6 Install the daily schedule

Once a manual run succeeds, install the launchd job:

```bash
bash scripts/install_launchd.sh
```

See [§5 Scheduling](#5-scheduling) for what this does and how to change the
run time.

## 4. Configuration

Every setting lives in `.env`. `src/config.py` reads it at startup and raises
a clear error listing every missing required variable.

### Required

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY` | Claude API key (`sk-ant-…`) |
| `NEWS_API_KEY` | NewsAPI.org key |
| `GMAIL_SENDER` | Gmail address used to send the report (SMTP login) |
| `GMAIL_APP_PASSWORD` | 16-char Gmail App Password |
| `REPORT_RECIPIENT` | Where the report email is delivered |
| `PORTFOLIO_TICKERS` | Comma-separated ticker symbols (see below) |

### Optional (defaults shown)

| Variable | Default | Notes |
|----------|---------|-------|
| `CLAUDE_MODEL` | `claude-sonnet-4-20250514` | Override to use a different Claude model |
| `CLAUDE_MAX_TOKENS` | `4096` | Cap on the HTML response size |
| `EMAIL_MAX_RESULTS` | `50` | Max emails returned by the email agent (FR-E-05) |
| `NEWS_MAX_ARTICLES` | `6` | Articles per topic (FR-N-05) |
| `LOG_LEVEL` | `INFO` | One of `DEBUG`/`INFO`/`WARNING`/`ERROR` |
| `REPORT_RUN_HOUR` | `6` | Documentation only; actual schedule is in the plist |

### Adding portfolio tickers

`PORTFOLIO_TICKERS` is a comma-separated list. Whitespace and case are
normalized; empty entries are dropped.

```
PORTFOLIO_TICKERS=AAPL,MSFT,VOO,QQQ,VTI
```

Each ticker should be a valid yfinance symbol (`yf.Ticker(t).history()` must
return data). For non-US tickers use the suffix yfinance expects, e.g.
`RELIANCE.NS`, `BARC.L`.

### Adding or changing news topics, countries, or market indices

All three are data-driven from `src/config.py`; no code changes needed to
extend the lists.

- `NEWS_TOPICS: list[str]` — the list of NewsAPI `/v2/everything` queries
  (one search per item). Each entry becomes its own sub-block in the
  Topics section. The dict key in `BriefingData.topics` is the snake_case
  form of the query (`"wall street"` → `"wall_street"`), but the original
  string is what gets sent as `q`.
- `TOP_HEADLINES_SOURCES: dict[str, dict[str, str]]` — keyed by a short
  stable code (e.g. `"us"`, `"in"`) used as the dict key in
  `BriefingData.top_headlines`. Each value is a dict containing:
  - `label` — human-readable name shown in the report
  - one or more NewsAPI `/v2/top-headlines` query params (`country=`,
    `sources=`, or `q=`), passed through verbatim
  The selector style varies by locale because NewsAPI's free tier no
  longer returns articles for every country code (e.g. `country=in`
  returns 0). The shipped default uses `country=us` for the US and a
  named-sources list (`the-times-of-india,the-hindu`) for India.
- `TOP_HEADLINES_PAGE_SIZE: int` — articles per locale (default 10).
- `MARKET_INDICES: dict[str, str]` — the macro indices. Add or remove
  `name → yfinance_symbol` entries to extend.

Total NewsAPI calls per run = `len(TOP_HEADLINES_SOURCES) + len(NEWS_TOPICS)`.
Keep this ≤ 20 (FR-N-07).

## 5. Scheduling

`scripts/install_launchd.sh` installs the daily schedule:

1. Substitutes `__PROJECT_ROOT__` in `launchd/com.dailybriefing.plist` with
   the project's real absolute path (so launchd, which does **not** expand
   `$HOME` inside plist values, has a usable path).
2. Writes the result to `~/Library/LaunchAgents/com.dailybriefing.plist`.
3. Unloads any existing job with the same label, then `launchctl load`s the
   new one.

The job runs **6:30 AM local time daily** via `StartCalendarInterval`.
`stdout` and `stderr` go to `logs/launchd.out.log` and `logs/launchd.err.log`
respectively, alongside the Python app's own `logs/briefing.log`.

### Changing the run time

Edit `launchd/com.dailybriefing.plist`, change the `Hour` and `Minute`
integer values inside `StartCalendarInterval`, and re-run the installer:

```bash
bash scripts/install_launchd.sh
```

The installer is idempotent — it unloads the existing job before reloading.

### Triggering a run on demand

```bash
launchctl start com.dailybriefing
```

### Uninstalling the schedule

```bash
launchctl unload ~/Library/LaunchAgents/com.dailybriefing.plist
rm ~/Library/LaunchAgents/com.dailybriefing.plist
```

## 6. Troubleshooting

### `Missing required environment variables: …`

`load_config()` couldn't find one or more variables. Make sure `.env` exists
in the project root and has every required variable from
[§4 Configuration](#4-configuration). The error message lists exactly what's
missing.

### `Gmail token file not found at 'token.json'.`

You haven't run the OAuth flow yet, or you ran it from a different working
directory. From the project root:

```bash
venv/bin/python scripts/authorize_gmail.py
```

### `gmail_oauth_credentials.json not found`

The OAuth client secrets aren't in the project root. Re-read
[§3.3](#33-drop-the-gmail-oauth-client-secrets-in-the-project-root). The
file must be at `./gmail_oauth_credentials.json`, not in `scripts/` or
anywhere else.

### `SMTPAuthenticationError`

The Gmail SMTP login failed. Almost always because `GMAIL_APP_PASSWORD` is
either missing, expired, or set to your regular Gmail password (which won't
work if you have 2FA on — and you should). Generate a fresh App Password at
https://myaccount.google.com/apppasswords and paste the 16-char string into
`.env`. The spaces in the displayed value don't matter — `python-dotenv`
preserves them.

### NewsAPI returns 429

You've hit NewsAPI's free-tier rate limit. The orchestrator surfaces this as
an error card for each affected topic but otherwise completes normally. The
free tier resets daily; if you hit it often, either upgrade your NewsAPI
plan or reduce `NEWS_MAX_ARTICLES` in `.env`.

### A single ticker is missing from the Portfolio section

Yfinance occasionally fails on individual symbols. The stocks agent logs a
WARNING and continues — the other tickers still appear. Check
`logs/briefing.log` for the specific error; if a symbol is consistently
missing, it may be wrong (e.g. an Indian stock without the `.NS` suffix).

### The launchd job doesn't fire at 6:30 AM

- Open Console.app and filter by "com.dailybriefing" for system-level errors.
- Check `logs/launchd.out.log` and `logs/launchd.err.log` for stdout/stderr.
- `launchctl list | grep dailybriefing` should show the job. If exit status
  is non-zero, the orchestrator failed — check `logs/briefing.log` for the
  Python-side reason.
- macOS aggressively delays scheduled jobs if your laptop is asleep at
  6:30 AM. The job runs at the next wake instead. This is launchd's design,
  not a bug.

### Re-running tests

```bash
venv/bin/pytest
```

The suite mocks every external API and SMTP server, so it runs offline in
under 5 seconds. Coverage is enforced at ≥ 80% by `pytest.ini`.

## 7. Architecture

```
src/
├── orchestrator.py         # Entry point; wires agents → Claude → save + send
├── config.py               # .env loading; TOP_HEADLINES_SOURCES, NEWS_TOPICS, MARKET_INDICES
├── models.py               # All result dataclasses (EmailResult, NewsResult, …)
├── exceptions.py           # BriefingAgentError hierarchy
├── prompt_builder.py       # Deterministic prompt assembly per SPEC §8
├── report_builder.py       # HTML save + Gmail SMTP send
└── agents/
    ├── email_agent.py      # Gmail OAuth + inbox fetch
    ├── stocks_agent.py     # yfinance prices + per-ticker headlines
    ├── market_agent.py     # yfinance index performance
    └── news_agent.py       # NewsAPI top-headlines (per country) + topic searches

scripts/
├── setup.sh                # One-command dev setup (venv + deps + dirs)
├── authorize_gmail.py      # Interactive OAuth flow → token.json
└── install_launchd.sh      # Substitute path + load the launchd job

launchd/
└── com.dailybriefing.plist # 6:30 AM daily schedule (template)

tests/                      # Mirrors src/; mocks all external calls
.claude/specs/              # SPEC.md (master) + TASKS.md (implementation list)
.claude/steering/           # Long-lived product + tech notes
```

Each agent returns a result dataclass with a `success: bool` field — the
orchestrator is built to tolerate partial failures, so one bad source
renders as an error card rather than killing the whole briefing
(SPEC §9, error handling strategy).

Times are UTC internally; only the display layer in the report shows local
time. All secrets are loaded from environment variables — never hardcoded.
