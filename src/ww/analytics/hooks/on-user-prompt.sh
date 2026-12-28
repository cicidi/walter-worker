#!/usr/bin/env bash
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)

# /pr-mode is carried out here and never reaches Claude (see pr_mode.py). No turn
# begins, so nothing is recorded: the session would stay "working" for ever.
if [[ "$raw" == *pr-mode* ]]; then
  reply=$(printf '%s' "$raw" | "$PY" "${0%/*}/pr_mode.py" prompt 2>/dev/null) || true
  if [[ -n "$reply" ]]; then printf '%s\n' "$reply"; exit 0; fi
fi
ensure_session "$raw"
[[ "$AGENT" == opencode ]] && exit 0  # its plugin sends a message only for /pr-mode

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the prompt on one line, which the state record keeps.
said=$(echo "$raw" | "$PY" "${0%/*}/record.py" prompt "$SEQ_FILE" "$SESSIONS/$SESSION_ID/messages.jsonl" 2>/dev/null) || true
# Nothing printed: the message was put in by Claude Code, not typed by the user.
# The session works again, and its count of prompts and its last prompt stay.
if [[ -z "$said" ]]; then record_state wake; exit 0; fi
record_state prompt "$said"
if [[ "$said" =~ ^/$LEAD_SKILL([[:space:]]|$) ]]; then : > "$SESSIONS/$SESSION_ID/lead"; fi

# The session is told again which sessions run in its checkout, when they are not the ones
# it was last told (walter-worker-swarm DSGN-J). As at the start, only in a catalogued
# checkout with a feature; that is looked at first, because it is quick. An error, or
# more than two seconds, adds nothing: the message goes on in every case.
[[ "$SESSION_ID" == "_unattributed" ]] && exit 0
printf '%s' "$raw" | SID="$SESSION_ID" HOOKS="${0%/*}" "$PY" -c '
import json, os, signal, sys
signal.signal(signal.SIGALRM, lambda *_: sys.exit(1))  # no "except Exception" on the way holds SystemExit
signal.alarm(2)
sys.path.insert(0, os.environ["HOOKS"])
from feature_gate import MARK, OWN_MARK, catalogued, checkout_of
root = checkout_of(os.path.realpath(json.load(sys.stdin).get("cwd") or os.getcwd()))
if root and catalogued(root):
    with open(os.path.join(root, "CLAUDE.local.md"), encoding="utf-8", errors="replace") as f:
        text = f.read()
    if OWN_MARK.search(text) or MARK.search(text):
        # The built package comes first; an older build has no package ww and reads the one of this plugin.
        sys.path.append(os.path.abspath(os.path.join(os.environ["HOOKS"], "..", "..", "..")))
        from ww.facts import told_again
        told = told_again(root, os.environ["SID"])
        if told:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": told}}))
' 2>/dev/null || true
