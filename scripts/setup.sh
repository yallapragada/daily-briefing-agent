#!/usr/bin/env bash
# Daily Briefing Agent — one-command dev setup.
# Creates a Python 3.11+ virtualenv, installs requirements, and creates
# the runtime directories. Safe to re-run.

set -euo pipefail

# Always operate from the project root, regardless of cwd at invocation.
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# --- locate a Python 3.11+ interpreter ---------------------------------
PY=""
for candidate in python3.13 python3.12 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PY="$candidate"
        break
    fi
done

if [ -z "$PY" ]; then
    echo "ERROR: Python 3.11 or newer is required but was not found." >&2
    echo "On macOS, install with:  brew install python@3.12" >&2
    exit 1
fi

echo "Using $PY ($($PY --version))"

# --- venv --------------------------------------------------------------
if [ ! -d venv ]; then
    echo "Creating virtualenv at ./venv ..."
    "$PY" -m venv venv
else
    echo "Reusing existing virtualenv at ./venv"
fi

# --- dependencies ------------------------------------------------------
echo "Upgrading pip ..."
venv/bin/pip install --upgrade pip >/dev/null

echo "Installing requirements ..."
venv/bin/pip install -r requirements.txt

# --- runtime directories ----------------------------------------------
mkdir -p reports logs
echo "Created runtime directories: ./reports, ./logs"

# --- next steps --------------------------------------------------------
cat <<'EOF'

================================================================
  Setup complete.
================================================================

Next steps:

  1. Fill in your secrets:
       cp .env.example .env
       # then edit .env with your real API keys + Gmail app password

  2. Download Gmail OAuth client secrets from the Google Cloud Console
     and save the file as ./gmail_oauth_credentials.json
       https://console.cloud.google.com/apis/credentials

  3. Authorize Gmail (one-time, opens a browser):
       venv/bin/python scripts/authorize_gmail.py

  4. Run a test briefing manually:
       venv/bin/python -m src.orchestrator

  5. Install the launchd schedule (TASK-014):
       bash scripts/install_launchd.sh

EOF
