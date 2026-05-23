"""One-time Gmail OAuth authorization for the daily briefing agent.

Run this once per machine to grant read-only Gmail access. It opens a
browser, prompts you to sign in to the Gmail account you want summarized,
and saves a refresh token to ``token.json`` so the agent can run unattended
on subsequent days.

Usage:
    venv/bin/python scripts/authorize_gmail.py
"""
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


SCOPES: list[str] = ["https://www.googleapis.com/auth/gmail.readonly"]
CLIENT_SECRETS_FILE: str = "gmail_oauth_credentials.json"
TOKEN_FILE: str = "token.json"


def _print_banner() -> None:
    bar = "=" * 60
    print()
    print(bar)
    print("Daily Briefing Agent — Gmail authorization")
    print(bar)
    print()
    print("This script will:")
    print("  1. Open a browser window to sign in to Gmail")
    print("  2. Ask you to sign in with the account you want summarized")
    print("  3. Ask you to grant read-only access ('gmail.readonly' scope)")
    print(f"  4. Save a refresh token to ./{TOKEN_FILE} so the agent can")
    print("     run unattended on later days")
    print()


def _print_missing_secrets_help() -> None:
    print(f"ERROR: {CLIENT_SECRETS_FILE} not found in the project root.")
    print()
    print("Download your OAuth client secrets from Google Cloud Console:")
    print("  https://console.cloud.google.com/apis/credentials")
    print()
    print("Steps:")
    print("  1. Create or select a project")
    print("  2. Enable the Gmail API for that project")
    print("  3. Configure the OAuth consent screen (external + your email")
    print("     as a test user is fine)")
    print("  4. Credentials → Create credentials → OAuth client ID")
    print("       Application type: Desktop app")
    print(f"  5. Download the JSON and save it as ./{CLIENT_SECRETS_FILE}")
    print()
    print("Then re-run this script.")


def main() -> int:
    _print_banner()

    if not Path(CLIENT_SECRETS_FILE).exists():
        _print_missing_secrets_help()
        return 1

    print(f"Looking for OAuth client secrets at: ./{CLIENT_SECRETS_FILE} ✓")
    print()
    try:
        input("Press Enter to open the browser for authorization (Ctrl-C to abort)... ")
    except KeyboardInterrupt:
        print("\nAborted.")
        return 1

    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
    creds = flow.run_local_server(port=0)

    Path(TOKEN_FILE).write_text(creds.to_json(), encoding="utf-8")

    try:
        service = build("gmail", "v1", credentials=creds)
        profile = service.users().getProfile(userId="me").execute()
        email = profile.get("emailAddress", "<unknown>")
    except Exception as exc:  # noqa: BLE001 — show but don't fail the script
        print()
        print(f"Authorized, but profile fetch failed: {exc}")
        print(f"Token saved to ./{TOKEN_FILE}")
        return 0

    bar = "=" * 60
    print()
    print(bar)
    print(f"Authorized as: {email}")
    print(f"Token saved to: ./{TOKEN_FILE}")
    print(bar)
    return 0


if __name__ == "__main__":
    sys.exit(main())
