"""One-shot NewsAPI diagnostic for the daily briefing agent.

Loads ``.env`` and probes the NewsAPI endpoints with variations of the
agent's current request shape so we can see *which* parameter is causing
the empty results we observed in the orchestrator run.

Read-only: makes ~10 GET requests, prints status + result counts, never
writes to disk or leaks the API key.

Usage:
    venv/bin/python scripts/diagnose_newsapi.py
"""
import os
import sys
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv


BASE = "https://newsapi.org/v2"
TIMEOUT = 15


def _hit(label: str, url: str, params: dict, api_key: str) -> None:
    """Make one call and print a one-line summary."""
    try:
        resp = requests.get(
            url,
            params=params,
            headers={"X-Api-Key": api_key},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        print(f"  ✗ {label:<55s}  REQUEST FAILED: {exc}")
        return

    if resp.status_code != 200:
        message = ""
        try:
            j = resp.json()
            message = j.get("message", "") or j.get("code", "")
        except Exception:
            message = resp.text[:120]
        print(f"  ✗ {label:<55s}  HTTP {resp.status_code} — {message}")
        return

    j = resp.json()
    total = j.get("totalResults", 0)
    returned = len(j.get("articles", []) or [])
    marker = "  " if returned > 0 else "← EMPTY"
    print(f"  {marker} {label:<55s}  totalResults={total:<8d} returned={returned}")


def main() -> int:
    load_dotenv()
    api_key = os.environ.get("NEWS_API_KEY")
    if not api_key:
        print("ERROR: NEWS_API_KEY not set in .env", file=sys.stderr)
        return 1

    print("=" * 78)
    print("NewsAPI diagnostic — ~10 calls, read-only")
    print("=" * 78)

    # Compute the same 'from' value the agent uses.
    now = datetime.now(tz=timezone.utc)
    from_24h = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
    from_72h = (now - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S")

    # --- /v2/top-headlines variations -------------------------------------
    print("\n--- /v2/top-headlines variations -----------------------------------------")
    _hit(
        "country=us, pageSize=10 (current agent call)",
        f"{BASE}/top-headlines",
        {"country": "us", "pageSize": "10"},
        api_key,
    )
    _hit(
        "country=in, pageSize=10 (current agent call) ← India",
        f"{BASE}/top-headlines",
        {"country": "in", "pageSize": "10"},
        api_key,
    )
    _hit(
        "sources=the-times-of-india,the-hindu (India workaround)",
        f"{BASE}/top-headlines",
        {"sources": "the-times-of-india,the-hindu", "pageSize": "10"},
        api_key,
    )
    _hit(
        "/v2/everything q=India sortBy=publishedAt (India workaround)",
        f"{BASE}/everything",
        {
            "q": "India",
            "sortBy": "publishedAt",
            "language": "en",
            "pageSize": "10",
        },
        api_key,
    )

    # --- /v2/everything topic variations ----------------------------------
    print("\n--- /v2/everything topic variations (testing the 24h-delay hypothesis) --")
    for topic in ("inflation", "vizag"):
        print(f"\nTopic: {topic!r}")
        _hit(
            "current (from=24h, sortBy=relevancy, language=en)",
            f"{BASE}/everything",
            {
                "q": topic,
                "from": from_24h,
                "sortBy": "relevancy",
                "pageSize": "6",
                "language": "en",
            },
            api_key,
        )
        _hit(
            "drop 'from', sortBy=publishedAt, language=en",
            f"{BASE}/everything",
            {
                "q": topic,
                "sortBy": "publishedAt",
                "pageSize": "6",
                "language": "en",
            },
            api_key,
        )
        _hit(
            "from=72h, sortBy=relevancy, language=en",
            f"{BASE}/everything",
            {
                "q": topic,
                "from": from_72h,
                "sortBy": "relevancy",
                "pageSize": "6",
                "language": "en",
            },
            api_key,
        )

    print("\n" + "=" * 78)
    print("Done. Look for the EMPTY markers above to spot which parameter combinations")
    print("are silently returning nothing.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
