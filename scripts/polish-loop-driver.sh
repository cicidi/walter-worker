#!/usr/bin/env bash
# Polish-loop driver — runs one manager cycle every POLISH_INTERVAL seconds (default 30 min).
# Designed to run inside tmux so it survives terminal close.
# Stop:  touch .polish-loop-stop   (checked between cycles)
# Cap:   POLISH_MAX_CYCLES (default 20)
set -u

# Default to the checkout this script lives in. It used to name the author's
# absolute path, so on any other machine the default pointed at a directory
# that does not exist and the driver failed on its first mkdir.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${POLISH_REPO:-$(cd "$SCRIPT_DIR/.." && pwd)}"
STATE="$REPO/docs/state/polish-loop.md"
RUNNER="$REPO/docs/state/RUNNER.md"
STOP="$REPO/.polish-loop-stop"
LOG="$REPO/docs/state/loop.log"
MANAGER_MODEL="${POLISH_MANAGER_MODEL:-zai-coding-plan/glm-5.4}"
INTERVAL="${POLISH_INTERVAL:-1800}"
MAX_CYCLES="${POLISH_MAX_CYCLES:-20}"

# Each cycle sends the repository to Z.ai's GLM through opencode, so the loop
# runs only when the cloud model allowed on this machine is zai (DSGN-D):
# llm.fallback in ~/.coworker/walter-worker.json, where llm.provider off allows
# none; when that file says nothing, the cloud_llm option in ~/.coworker/coworker.yaml.
CLOUD_LLM=$(python3 -c '
import json, sys
llm = json.load(open(sys.argv[1], encoding="utf-8")).get("llm") or {}
print("off" if str(llm.get("provider", "")).lower() == "off" else str(llm.get("fallback") or "").lower())
' "${COWORKER_CONFIG:-$HOME/.coworker/walter-worker.json}" 2>/dev/null)
[[ -n "$CLOUD_LLM" ]] || CLOUD_LLM=$(awk '/^options:/ { o = 1; next } o && /^[^ \t#]/ { o = 0 }
  o && $1 == "cloud_llm:" { v = $2; gsub(/["'\'']/, "", v); print tolower(v) }' \
  "$HOME/.coworker/coworker.yaml" 2>/dev/null)
if [[ "$CLOUD_LLM" != "zai" ]]; then
  echo "[driver] not started: the cloud model allowed here is ${CLOUD_LLM:-off}, not zai. This loop sends the repository to Z.ai." >&2
  echo "[driver] To allow it, run: coworker config set llm.fallback zai (or set cloud_llm to zai with /plugin configure walter-worker@walter-worker), and set up the Z.ai key in opencode." >&2
  exit 1
fi

# macOS has no `timeout`; Homebrew's coreutils calls it gtimeout. With neither, a cycle runs without a limit.
TIMEOUT=$(command -v timeout || command -v gtimeout || true)
[[ -n "$TIMEOUT" ]] || echo "[driver] no timeout command: a cycle that hangs is not stopped" >&2

mkdir -p "$REPO/docs/state" "$REPO/docs/state/tasks"
echo "[driver] START $(date -Is) repo=$REPO interval=${INTERVAL}s max=$MAX_CYCLES model=$MANAGER_MODEL" | tee -a "$LOG"

cycle=0
while (( cycle < MAX_CYCLES )); do
  if [[ -f "$STOP" ]]; then
    echo "[driver] STOP file present at cycle $cycle — exiting" | tee -a "$LOG"
    break
  fi
  cycle=$((cycle + 1))
  start=$(date +%s)
  echo "[driver] === cycle $cycle START $(date -Is) ===" | tee -a "$LOG"

  # One manager cycle. cd so opencode runs in repo context.
  cd "$REPO" || { echo "[driver] cd failed" | tee -a "$LOG"; break; }
  set +e
  ${TIMEOUT:+"$TIMEOUT" "${POLISH_CYCLE_TIMEOUT:-1500}"} opencode run --dir "$REPO" -m "$MANAGER_MODEL" "$(cat "$RUNNER")" >> "$LOG" 2>&1
  rc=$?
  set -e
  end=$(date +%s); elapsed=$((end - start))
  echo "[driver] cycle $cycle END rc=$rc elapsed=${elapsed}s" | tee -a "$LOG"

  # Read-only early-stop check: if state says no pending tasks or only needs-human left.
  if grep -q "LOOP-HALT: no actionable tasks" "$STATE" 2>/dev/null; then
    echo "[driver] LOOP-HALT marker found — exiting" | tee -a "$LOG"
    break
  fi

  remaining=$(( INTERVAL - elapsed ))
  if (( remaining > 0 )); then
    echo "[driver] sleeping ${remaining}s..." | tee -a "$LOG"
    sleep "$remaining"
  fi
done

echo "[driver] FINISHED after $cycle cycles $(date -Is)" | tee -a "$LOG"
