#!/usr/bin/env bash
# Install the Daily Briefing Agent launchd schedule.
#
# Expands __PROJECT_ROOT__ in launchd/com.dailybriefing.plist to the
# project's real absolute path, writes the result to
# ~/Library/LaunchAgents/com.dailybriefing.plist, and loads it with
# launchctl. Safe to re-run — an already-loaded job is unloaded first.

set -euo pipefail

LABEL="com.dailybriefing"
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$PROJECT_ROOT/launchd/$LABEL.plist"

# Expand $HOME to its absolute value before constructing target paths.
HOME_ABS="$(cd "$HOME" && pwd)"
TARGET_DIR="$HOME_ABS/Library/LaunchAgents"
TARGET="$TARGET_DIR/$LABEL.plist"

# --- sanity checks ----------------------------------------------------

if [ ! -f "$TEMPLATE" ]; then
    echo "ERROR: plist template not found at $TEMPLATE" >&2
    exit 1
fi

if [ ! -x "$PROJECT_ROOT/venv/bin/python3" ]; then
    echo "ERROR: $PROJECT_ROOT/venv/bin/python3 not found." >&2
    echo "Run scripts/setup.sh first." >&2
    exit 1
fi

mkdir -p "$TARGET_DIR"

# --- unload existing job if present ----------------------------------

if launchctl list 2>/dev/null | awk '{print $3}' | grep -qx "$LABEL"; then
    echo "Unloading existing $LABEL ..."
    launchctl unload "$TARGET" 2>/dev/null || true
fi

# --- substitute placeholder and write to LaunchAgents ----------------

echo "Writing $TARGET"
echo "  with PROJECT_ROOT=$PROJECT_ROOT"
# `|` as sed delimiter so paths containing `/` don't break the expression.
sed "s|__PROJECT_ROOT__|$PROJECT_ROOT|g" "$TEMPLATE" > "$TARGET"

# --- load --------------------------------------------------------------

echo "Loading launchd job ..."
launchctl load "$TARGET"

# --- confirmation -----------------------------------------------------

cat <<EOF

================================================================
  ✓ launchd job installed and loaded.

  Label:     $LABEL
  Schedule:  6:30 AM daily (local time)
  Plist:     $TARGET
  Logs:      $PROJECT_ROOT/logs/launchd.{out,err}.log

  Trigger a run now:
      launchctl start $LABEL

  Uninstall later:
      launchctl unload "$TARGET"
      rm "$TARGET"
================================================================
EOF
