#!/usr/bin/env bash
# Opens the Cartly chat page in its own Chrome window (isolated throwaway profile, behind other apps).
# Usage: open_chat_window.sh SCENARIO TOKEN [BASE]
set -euo pipefail
SCENARIO="${1:?scenario}"; TOKEN="${2:?token}"; BASE="${3:-http://127.0.0.1:8791}"
PROFILE="${TMPDIR:-/tmp}/ember-chat-profile"
pkill -f -- "--user-data-dir=$PROFILE" 2>/dev/null || true
sleep 1
rm -rf "$PROFILE"
open -n -g -a "Google Chrome" --args --user-data-dir="$PROFILE" --no-first-run --no-default-browser-check --new-window "$BASE/shop?scenario=$SCENARIO&t=$TOKEN"
echo "opened $SCENARIO window"
