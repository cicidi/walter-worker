#!/bin/sh
# Entry of the coworker installer (DSGN-B): finds uv, then runs
# src/coworker/installer.py with a Python 3.11 or later that uv provides.
# The calls, the rules and the output contract are at the top of that file.
#
#   sh setup/coworker-installer.sh plugin [--session-source S]   (SessionStart JSON on stdin)
#   sh setup/coworker-installer.sh script [--source DIR] [--commit SHA]
#
# DIR defaults to the checkout this script is in. Plugin mode builds only when the
# session source is `startup`; resume, clear and compact return at once, before uv.
set -u
root=$(cd "$(dirname "$0")/.." && pwd -P)
mode=${1:-}

if [ "$mode" = plugin ]; then
  session_source=
  prev=
  for arg in "$@"; do
    [ "$prev" = --session-source ] && session_source=$arg
    prev=$arg
  done
  if [ -z "$session_source" ] && [ ! -t 0 ]; then
    session_source=$(cat | tr -d '\n' \
      | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')
  fi
  [ "$session_source" = startup ] || exit 0
  set -- "$@" --session-source "$session_source"
fi

uv=$(command -v uv 2>/dev/null || true)
for place in "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv" /opt/homebrew/bin/uv; do
  [ -z "$uv" ] && [ -x "$place" ] && uv=$place
done
if [ -z "$uv" ]; then
  echo '{"status": "no-uv", "message": "walter-worker needs uv to build its program. Install uv with `curl -LsSf https://astral.sh/uv/install.sh | sh`, then start a new session."}'
  exit 1
fi

UV_PYTHON_INSTALL_DIR="$HOME/.coworker/python"
UV_PYTHON_BIN_DIR="$HOME/.coworker/python/bin"
UV_CACHE_DIR="$HOME/.coworker/cache/uv"
COWORKER_UV=$uv
export UV_PYTHON_INSTALL_DIR UV_PYTHON_BIN_DIR UV_CACHE_DIR COWORKER_UV
exec "$uv" run --quiet --no-project --no-config --python ">=3.11" \
  python -I "$root/src/coworker/installer.py" "$@" --self-root "$root"
