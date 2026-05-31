#!/usr/bin/env bash
# Install the Daily Briefing Agent systemd timer.
#
# Expands __PROJECT_ROOT__ and __USER__ in the unit templates, writes
# them to /etc/systemd/system/, reloads systemd, and enables the timer.
# Safe to re-run — existing units are overwritten and the timer is
# restarted.
#
# Requires sudo. Intended to be run on the deployment host (the
# Paperspace VM), not on the developer's Mac.

set -euo pipefail

LABEL_SERVICE="daily-briefing.service"
LABEL_TIMER="daily-briefing.timer"

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_TEMPLATE="$PROJECT_ROOT/systemd/$LABEL_SERVICE"
TIMER_TEMPLATE="$PROJECT_ROOT/systemd/$LABEL_TIMER"

TARGET_DIR="/etc/systemd/system"
SERVICE_TARGET="$TARGET_DIR/$LABEL_SERVICE"
TIMER_TARGET="$TARGET_DIR/$LABEL_TIMER"

RUN_USER="${SUDO_USER:-$USER}"

# --- sanity checks ----------------------------------------------------

if [ ! -f "$SERVICE_TEMPLATE" ]; then
    echo "ERROR: service template not found at $SERVICE_TEMPLATE" >&2
    exit 1
fi

if [ ! -f "$TIMER_TEMPLATE" ]; then
    echo "ERROR: timer template not found at $TIMER_TEMPLATE" >&2
    exit 1
fi

if [ ! -x "$PROJECT_ROOT/venv/bin/python" ]; then
    echo "ERROR: $PROJECT_ROOT/venv/bin/python not found." >&2
    echo "Run scripts/setup.sh first." >&2
    exit 1
fi

mkdir -p "$PROJECT_ROOT/logs"

# --- substitute placeholders and write to /etc/systemd/system --------

echo "Writing $SERVICE_TARGET"
echo "  with PROJECT_ROOT=$PROJECT_ROOT"
echo "  with USER=$RUN_USER"
# `|` as sed delimiter so paths containing `/` don't break the expression.
sudo sed -e "s|__PROJECT_ROOT__|$PROJECT_ROOT|g" \
         -e "s|__USER__|$RUN_USER|g" \
         "$SERVICE_TEMPLATE" | sudo tee "$SERVICE_TARGET" >/dev/null

echo "Writing $TIMER_TARGET"
sudo cp "$TIMER_TEMPLATE" "$TIMER_TARGET"

# --- reload + enable --------------------------------------------------

echo "Reloading systemd ..."
sudo systemctl daemon-reload

echo "Enabling and starting $LABEL_TIMER ..."
sudo systemctl enable --now "$LABEL_TIMER"

# --- confirmation -----------------------------------------------------

cat <<EOF

================================================================
  systemd timer installed and enabled.

  Service:   $LABEL_SERVICE
  Timer:     $LABEL_TIMER
  Schedule:  06:30 daily (local time — set with timedatectl)
  Run as:    $RUN_USER
  Logs:      $PROJECT_ROOT/logs/systemd.{out,err}.log
             journalctl -u $LABEL_SERVICE

  Trigger a run now:
      sudo systemctl start $LABEL_SERVICE

  Inspect schedule:
      systemctl list-timers $LABEL_TIMER

  Uninstall later:
      sudo systemctl disable --now $LABEL_TIMER
      sudo rm $SERVICE_TARGET $TIMER_TARGET
      sudo systemctl daemon-reload
================================================================
EOF
