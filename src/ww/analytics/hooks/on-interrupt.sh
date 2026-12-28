#!/usr/bin/env bash
# Interrupt hook of Codex (hooks/codex.json): the user stopped the turn, so the session is back at its prompt.
# Claude Code has no such event; there its own list of sessions tells it (dashboard/live.py).
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
ensure_session "$(cat)"
record_state start
exit 0
