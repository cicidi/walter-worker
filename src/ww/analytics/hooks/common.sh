#!/usr/bin/env bash
# While the old install is on this machine (install-and-uninstall DSGN-H), its hooks in
# settings.json do this work, so the plugin's hooks stop here. The plugin's session
# start sets and clears the flag. The old install's own copies, in our folder,
# always go on, by whichever of the folder's names they were called.
source "${BASH_SOURCE[0]%/*}/places.sh"
ww_folder
# shellcheck disable=SC2154  # places.sh sets ww_dir
OURS="$ww_dir"
if [[ -f "$OURS/old-install-present" && ! "${BASH_SOURCE[0]%/*}" -ef "$OURS/analytics/hooks" ]]; then exit 0; fi
BASE="$OURS/analytics"
SESSIONS="$BASE/sessions"

# Before a write: the folder is made when it is missing (DSGN-L of walter-worker), and it can then be another
# one than was found above, when a session beside this one made it.
make_ours() {
  ww_make_folder
  OURS="$ww_dir"
  BASE="$OURS/analytics"
  SESSIONS="$BASE/sessions"
}

# The program and the Python every hook uses (install-and-uninstall DSGN-B): the
# ones the plugin's session start builds in ~/.ww/bin. A program of the
# same name on the PATH is never called. A build from before the name ww has only the old one. CW is empty until the build exists; the
# hooks then do nothing. The system python3 stands in for Python only.
CW=
for name in ww coworker; do
  [[ -x "$OURS/bin/$name" ]] && { CW="$OURS/bin/$name"; break; }
done
PY="$OURS/bin/python"; [[ -x "$PY" ]] || PY=python3
export CW

# The skills that make a session a lead.
# shellcheck disable=SC2034  # read by the hooks that source this file
LEAD_SKILL='(walter-worker:)?(worktree-lead|lead-watch)'

generate_session_id() {
  echo "$(date +%Y-%m-%d-T%H%M%S)-$(openssl rand -hex 3)"
}

# Parse session_id from stdin JSON (is piped in via ensure_session's caller).
# Claude Code never sets $SESSION_ID env var; the real id is in the hook JSON.
# The second line is the agent that sent it, as feature_gate.other_agent tells them apart; the third is the tool.
_parse_session() {
  echo "$1" | "$PY" -c "import sys,json
d = json.load(sys.stdin)
print(d.get('session_id') or '')
print('opencode' if d.get('agent') == 'opencode' else 'codex' if 'turn_id' in d or str(d.get('transcript_path')).rpartition('/')[2].startswith('rollout-') else 'claude-code')
print(d.get('tool_name') or '')" 2>/dev/null || true
}

ensure_session() {
  local input="$1"
  local sid=""
  AGENT=claude-code
  TOOL=""
  # shellcheck disable=SC2034  # on-pre-tool.sh reads TOOL
  { IFS= read -r sid; IFS= read -r AGENT; IFS= read -r TOOL; } < <(_parse_session "$input") || true
  # Nothing is recorded for OpenCode: its sessions come from its own database (analytics-listener QUES-S). The state
  # for the Live page is written by on-opencode.sh.
  if [[ "$AGENT" == opencode ]]; then SESSION_ID="$sid"; return 0; fi
  make_ours

  if [[ -n "$sid" ]]; then
    SESSION_ID="$sid"
    local folder="$SESSIONS/$SESSION_ID" pending
    # A previous hook may have stopped after mkdir. Publish only a complete
    # file, and never replace the creation time chosen by another hook.
    if [[ ! -e "$folder/session.yaml" ]] && mkdir -p "$folder" &&
        pending=$(mktemp "$folder/.session.XXXXXXXX"); then
      if cat > "$pending" <<YAML
session_id: "$(escape_yaml "$SESSION_ID")"
created: "$(date '+%Y-%m-%dT%H:%M:%S%z')"
ide: "$AGENT"
cwd: "$(escape_yaml "$(pwd)")"
YAML
      then
        ln "$pending" "$folder/session.yaml" 2>/dev/null || true
      fi
      rm -f "$pending"
    fi
  else
    # Quarantine — no session_id in the JSON payload
    mkdir -p "$SESSIONS/_unattributed"
    SESSION_ID="_unattributed"
  fi
  # Read by the hooks that source this file, which hand it to record.py.
  # shellcheck disable=SC2034
  SEQ_FILE="$SESSIONS/$SESSION_ID/.seq"
}

escape_json() {
  echo "$1" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr -d '\n'
}

# Escape a value for a double-quoted YAML scalar. session.yaml is written with
# double quotes, so a value containing one - a cwd like /home/x/dir-with-"quote"
# - closed the scalar early and made the whole file unparseable, losing the
# session's metadata to every real YAML reader.
escape_yaml() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'
}

# Replaces the session's live state record: the file the dashboard reads to
# show whether a session is working, waiting or idle (analytics-dashboard
# DSGN-J). One key=value line per field. `prompts` and `tools` count what has
# happened since the last Stop, which is when the database was last brought up
# to date, so the page can add them to the database's totals. `tool` and
# `detail` are the last tool called in the turn and what the call was for.
# Events of one session can run at the same time (parallel tool calls) and the
# last writer wins, so a count can run low until the next Stop puts it right.
# $1 is the event: start, prompt, wake, tool-start, tool-end, ask, notify, stop or end.
# wake is a turn Claude Code started itself, with a message of its own.
# With prompt, $2 is the prompt on one line; it is kept until the next one.
# With tool-start, $2 is the tool's name and $3 what the call is for. $4 is the
# spec folder the call writes to; it is kept until a call writes to another.
# With tool-end, $2 is what the user answered in a choice dialog. The dialog's
# question is then what Claude said last, and the answer what the user said last.
# With ask, which only OpenCode has, $2 is the tool that asks the user and $3 what for.
# With stop, $2 is the question the reply ends with, if it ends with one; it
# goes at the next prompt. $3 is how the reply ends, and is kept until the next.
# $4 is what the work is ready for when the reply says it is finished; the next
# turn clears it.
# DOOR is how a session of OpenCode is answered: the name of its socket, or why it has none (DSGN-EJ of the web
# dashboard). The records of the other agents have no such line.
# Like every hook it never fails and never prints.
DOOR=""
# A value of the state record on one line: every sign that ends a line or cannot be seen becomes a space,
# so that a value cannot name another field or folder.
one_line() {
  local v="$1"
  v=${v//$'\n'/ }
  v=${v//$'\r'/ }
  v=${v//$'\v'/ }
  v=${v//$'\f'/ }
  v=${v//$'\x1c'/ }
  v=${v//$'\x1d'/ }
  v=${v//$'\x1e'/ }
  v=${v//$'\x1f'/ }
  v=${v//$'\xc2\x85'/ }
  v=${v//$'\xe2\x80\xa8'/ }
  v=${v//$'\xe2\x80\xa9'/ }
  printf '%s' "$v"
}
record_state() {
  [[ "$SESSION_ID" == "_unattributed" ]] && return 0
  make_ours
  # The state file is replaced, so lock a stable inode outside the Live
  # reader's directory. The shell holds fd 9 until the update returns.
  mkdir -p "$OURS/locks/live" 2>/dev/null || return 0
  _update_live "$@" 2>/dev/null 9>>"$OURS/locks/live/$SESSION_ID" || return 0
}

_update_live() {
  # macOS has fcntl.flock but no flock command. Bound only the lock wait.
  "$PY" -c '
import fcntl, time

deadline = time.monotonic() + 2
while time.monotonic() < deadline:
    try:
        fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
        break
    except BlockingIOError:
        time.sleep(max(0, min(0.01, deadline - time.monotonic())))
else:
    raise SystemExit(1)
' || return 0
  local event="$1" dir="$BASE/live" now key value
  local state="" old="" since="" turn="" prompts=0 tools=0 tmux_name="" found="" tool="" detail="" question="" said="" reply="" ready="" spec="" agent=""
  local file="$dir/$SESSION_ID"
  now=$(date +%s 2>/dev/null) || return 0
  if [[ -f "$file" ]]; then
    while IFS='=' read -r key value; do
      case "$key" in
        state) old="$value" ;;
        since) since="$value" ;;
        turn) turn="$value" ;;
        prompts) prompts="$value" ;;
        tools) tools="$value" ;;
        tmux) tmux_name="$value" ;;
        tool) tool="$value" ;;
        detail) detail="$value" ;;
        question) question="$value" ;;
        prompt) said="$value" ;;
        reply) reply="$value" ;;
        ready) ready="$value" ;;
        spec) spec="$value" ;;
        agent) agent="$value" ;;
      esac
    done < "$file" 2>/dev/null
  fi
  [[ "$prompts" =~ ^[0-9]+$ ]] || prompts=0
  [[ "$tools" =~ ^[0-9]+$ ]] || tools=0
  case "$event" in
    start) state=idle; tool=""; detail=""; question="" ;;
    prompt) ready=""; state=working; turn=$now; prompts=$((prompts + 1)); tool=""; detail=""; question=""; said="${2:-}" ;;
    wake) ready=""; state=working; turn=$now; tool=""; detail=""; question="" ;;
    tool-start) ready=""; state=working; tools=$((tools + 1)); tool="${2:-}"; detail="${3:-}"; question=""; spec="${4:-$spec}" ;;
    tool-end)
      state=working
      if [[ -n "${2:-}" ]]; then reply="$detail"; said="$2"; fi ;;
    ask) state=waiting; tool="${2:-}"; detail="${3:-}"; question="" ;;
    notify)
      # While Claude works, a notification means it needs the user. At the
      # prompt it is only a reminder, and the state stays as it was.
      if [[ "$old" == working || "$old" == waiting ]]; then state=waiting; else state=${old:-idle}; fi ;;
    stop) state=idle; prompts=0; tools=0; tool=""; detail=""; question="${2:-}"; reply="${3:-}"; ready="${4:-}" ;;
    end) state=ended; tool=""; detail=""; question="" ;;
    *) return 0 ;;
  esac
  [[ "$state" == "$old" && -n "$since" ]] || since=$now
  # Tool events are the frequent ones: they keep the tmux name already found.
  # So does an event tmux cannot answer for: when its window is closed, the
  # pane is gone by the time SessionEnd runs.
  if [[ "$event" != tool-* ]]; then
    if [[ -z "${TMUX:-}" ]]; then
      tmux_name=""
    else
      found=$(tmux display-message -p ${TMUX_PANE:+-t "$TMUX_PANE"} '#S' 2>/dev/null) && [[ -n "$found" ]] && tmux_name=$found
    fi
  fi
  mkdir -p "$dir" 2>/dev/null || return 0
  chmod 700 "$dir" 2>/dev/null || :
  { printf 'state=%s\nsince=%s\nlast=%s\nturn=%s\nprompts=%s\ntools=%s\ntmux=%s\ncwd=%s\ntool=%s\ndetail=%s\nquestion=%s\nprompt=%s\nreply=%s\nready=%s\nspec=%s\nagent=%s\n' \
    "$(one_line "$state")" "$since" "$now" "$turn" "$prompts" "$tools" "$(one_line "$tmux_name")" "$(one_line "$PWD")" \
    "$(one_line "$tool")" "$(one_line "$detail")" "$(one_line "$question")" "$(one_line "$said")" "$(one_line "$reply")" "$(one_line "$ready")" "$(one_line "$spec")" "$(one_line "${AGENT:-$agent}")"
    [[ -z "$DOOR" ]] || printf 'door=%s\n' "$DOOR"; } > "$dir/.$SESSION_ID.$$" 2>/dev/null &&
    chmod 600 "$dir/.$SESSION_ID.$$" 2>/dev/null && mv -f "$dir/.$SESSION_ID.$$" "$file" 2>/dev/null
  return 0
}
