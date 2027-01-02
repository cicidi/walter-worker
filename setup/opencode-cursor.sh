#!/bin/sh
# walter-worker for opencode and cursor (DSGN-G, ARD-C): install, update, uninstall.
#
#   curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/setup/opencode-cursor.sh | sh -s -- install
#
# It does not need a checkout: it clones walter-worker and the-super-lab into
# ~/.coworker/src/, builds coworker with setup/coworker-installer.sh (DSGN-B), and
# links the skill folders into ~/.config/opencode/skills/ and ~/.cursor/skills/.
# POSIX sh, so it runs the same on Linux and macOS.
#
# It has no places.sh beside it, so it writes the folder's two names itself. On a machine that
# moved, or a new one, the folder is ~/.ww and ~/.coworker is a link to it (walter-worker DSGN-L).
set -u

usage() {
  cat <<EOF
Usage: opencode-cursor.sh install [--personal] [--tracker-repo OWNER/REPO] [--cloud-llm VALUE]
       opencode-cursor.sh update [--personal]
       opencode-cursor.sh uninstall

  install    Clone walter-worker and the-super-lab into $CW/src/, build coworker,
             link the skills into opencode and cursor, register the opencode analytics plugin.
             Without the Claude Code walter-worker plugin it asks for the two options.
  update     Pull both clones, rebuild when walter-worker changed, refresh the skill links.
  uninstall  Remove the skill links, the opencode plugin entry and the clones in $CW/src/.
             A clone with work of your own (changes, commits, stashes) is kept and named.
             The rest of $CW/ (the program, your data and settings) stays.

  --personal              this is a personal machine: also link the-super-lab personal-skills/,
                          and keep "profile": "personal" in $CW/walter-worker.json.
                          Without it the profile in that file decides (default: work).
  --tracker-repo REPO     owner/repo of your private GitHub tracker (empty: local tracker)
  --cloud-llm VALUE       off, deepseek or gemini (default off)

Environment: WW_REPO_URL and TSL_REPO_URL replace the two repository URLs.
EOF
}

log() { printf '%s\n' "$*"; }
die() { printf 'walter-worker: %s\n' "$*" >&2; exit 1; }

[ -n "${HOME:-}" ] || die "HOME is not set."
# The folder in use, as places.sh finds it.
use_folder() {
  CW="$HOME/.ww"
  if [ ! -f "$CW/.walter-worker" ]; then
    if [ -e "$CW" ] || [ -L "$CW" ] || [ -e "$HOME/.coworker" ]; then CW="$HOME/.coworker"; fi
  fi
  SRC="$CW/src"
  WW="$SRC/walter-worker"
  TSL="$SRC/the-super-lab"
  PLUGIN_PATH="$WW/.opencode/coworker-analytics"
}
use_folder
WW_REPO_URL=${WW_REPO_URL:-https://github.com/cicidi/walter-worker.git}
TSL_REPO_URL=${TSL_REPO_URL:-https://github.com/cicidi/the-super-lab.git}
OPENCODE_DIR="$HOME/.config/opencode"
OPENCODE_SKILLS="$OPENCODE_DIR/skills"
OPENCODE_CONFIG="$OPENCODE_DIR/config.json"
CURSOR_SKILLS="$HOME/.cursor/skills"
SKIPPED=""
FAILED=""
LINKED=""
LINKS_MADE=0
LINKS_SKIPPED=0
LINKS_FAILED=0
unset ARG_TRACKER ARG_CLOUD

# A new machine gets ~/.ww with its marker, and ~/.coworker as a link to it, before anything is
# written; a machine that lost the link gets it back. A folder that is there stays as it is.
make_folder() {
  if [ ! -e "$HOME/.coworker" ] && [ ! -L "$HOME/.coworker" ]; then
    if [ -f "$HOME/.ww/.walter-worker" ] || { [ ! -e "$HOME/.ww" ] && [ ! -L "$HOME/.ww" ]; }; then
      ln -s .ww "$HOME/.coworker" || die "cannot write in $HOME."
    fi
  fi
  if [ "$(readlink "$HOME/.coworker")" = .ww ]; then
    mkdir -p "$HOME/.ww" && touch "$HOME/.ww/.walter-worker" || die "cannot create $HOME/.ww."
  fi
  use_folder
}

# Does this link lead into src/ in our folder? A link from before the move says the older name.
ours() {
  case "$(readlink "$1")" in "$HOME/.ww/src/"*|"$HOME/.coworker/src/"*) return 0 ;; esac
  return 1
}

# Small Python helpers, run with coworker's own Python (~/.coworker/bin/python).
HELPER='
import json, os, sys
# The built package comes first; an older build has no package ww and reads the one of the clone.
sys.path.append(sys.argv[1])
cmd, args = sys.argv[2], sys.argv[3:]
if cmd == "options-get":
    from ww.options import read_options
    o = read_options()
    print(o.tracker_repo)
    print(o.cloud_llm)
elif cmd == "options-set":
    from ww.options import mirror_plugin_options
    mirror_plugin_options(os.environ)
elif cmd == "profile":
    # The profile of this machine (ww/settings.py). With an argument and no
    # profile set yet, the argument is kept as the profile.
    from ww.settings import find, get, set_user
    if args and (args[0] == "set" or find("profile").layer == "default"):
        set_user("profile", "personal")
    print(get("profile"))
elif cmd == "opencode-enabled":
    from ww.options import set_opencode_enabled
    set_opencode_enabled(args[0] == "true")
elif cmd in ("plugin-add", "plugin-remove"):
    config, *mine = args
    plugin = mine[0]
    cfg = {}
    if os.path.exists(config):
        with open(config) as f:
            cfg = json.load(f)
    # Only this entry changes; a file that already says the same is not rewritten (DSGN-L).
    before = list(cfg.get("plugin", []))
    plugins = cfg.setdefault("plugin", [])
    if cmd == "plugin-add":
        # An entry an earlier checkout left points at a folder that is gone; other plugins stay.
        plugins[:] = [p for p in plugins
                      if p == plugin or not p.rstrip("/").endswith("/.opencode/coworker-analytics")]
        if plugin not in plugins:
            plugins.append(plugin)
    else:
        if not set(mine) & set(plugins):
            sys.exit(0)
        plugins[:] = [p for p in plugins if p not in mine]
        if not plugins:
            del cfg["plugin"]
    if "plugin" in cfg and plugins == before:
        sys.exit(0)
    # As `ww sync` writes it: a copy in ~/.coworker/backups/ first, then replaced in one step.
    from ww.adapters.claude import _write_json_atomic
    from pathlib import Path
    _write_json_atomic(Path(config), cfg)
'

py() {
  python="$CW/bin/python"
  [ -x "$python" ] || return 1
  "$python" -I -c "$HELPER" "$WW/src" "$@"
}

has_opencode() { command -v opencode >/dev/null 2>&1 || [ -d "$OPENCODE_DIR" ]; }
has_cursor() { [ -d "$HOME/.cursor" ]; }

plugin_installed() {
  file="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/installed_plugins.json"
  [ -f "$file" ] && grep -q '"walter-worker@' "$file"
}

tty_ok() { ( : </dev/tty ) 2>/dev/null; }

valid_cloud() {
  case "$1" in off|deepseek|gemini) return 0 ;; *) return 1 ;; esac
}

# Clone `url` into `dir` from master, or fast-forward an existing clone.
fetch() {
  url=$1 dir=$2
  if [ -d "$dir/.git" ]; then
    git -C "$dir" pull --ff-only --quiet || die "could not update $dir (git pull --ff-only failed)."
  else
    mkdir -p "$SRC" || die "cannot create $SRC."
    git clone --quiet --branch master "$url" "$dir" || die "could not clone $url."
  fi
}

# Build coworker (DSGN-B); the installer prints nothing or one JSON line.
build() {
  commit=$(git -C "$WW" rev-parse HEAD) || die "no commit in $WW."
  out=$(sh "$WW/setup/coworker-installer.sh" script --source "$WW" --commit "$commit")
  code=$?
  status=$(printf '%s' "$out" | sed -n 's/.*"status": *"\([a-z-]*\)".*/\1/p')
  message=$(printf '%s' "$out" | sed -n 's/.*"message": *"\(.*\)"}$/\1/p' | sed 's/\\"/"/g')
  [ -n "$message" ] && log "$message"
  [ "$code" -eq 0 ] || die "building coworker failed${status:+ ($status)}; see $CW/install.log."
  if [ "$status" = built ]; then
    log "Program built at $CW/bin/ww."
  else
    log "walter-worker is up to date."
  fi
}

in_list() {
  printf '%s\n' "$1" | grep -Fxq -e "  $2"
}

add_skipped() {
  in_list "$SKIPPED" "$1" && return 0
  SKIPPED="$SKIPPED
  $1"
  LINKS_SKIPPED=$((LINKS_SKIPPED + 1))
}

add_failed() {
  in_list "$FAILED" "$1" && return 0
  FAILED="$FAILED
  $1"
  LINKS_FAILED=$((LINKS_FAILED + 1))
}

add_linked() {
  in_list "$LINKED" "$1" && return 0
  LINKED="$LINKED
  $1"
  LINKS_MADE=$((LINKS_MADE + 1))
}

# Link every skill folder under `root` into `dest`. A folder counts when it holds
# SKILL.md or other .md files (spec-html-standard/ holds standards skills read).
link_tree() {
  root=$1 dest=$2
  [ -d "$root" ] || return 0
  for dir in "$root"/*/; do
    dir=${dir%/}
    [ -d "$dir" ] || continue
    ls "$dir"/*.md >/dev/null 2>&1 || continue
    name=${dir##*/}
    target="$dest/$name"
    if [ -L "$target" ]; then
      if ours "$target"; then
        if ! rm -f "$target" 2>/dev/null; then add_failed "$target"; continue; fi
      else
        add_skipped "$target"
        continue
      fi
    elif [ -e "$target" ]; then
      add_skipped "$target"
      continue
    fi
    if ! ln -s "$dir" "$target" 2>/dev/null; then
      add_failed "$target"
    else
      add_linked "$target"
    fi
  done
}

# Remove the links in `dest` that point into ~/.coworker/src/; nothing else.
unlink_ours() {
  dest=$1
  [ -d "$dest" ] || return 0
  for link in "$dest"/*; do
    [ -L "$link" ] || continue
    if ours "$link"; then
      rm -f "$link" 2>/dev/null || add_failed "$link"
    fi
  done
}

has_personal_links() {
  for dest in "$OPENCODE_SKILLS" "$CURSOR_SKILLS"; do
    for link in "$dest"/*; do
      [ -L "$link" ] || continue
      ours "$link" || continue
      case "$(readlink "$link")" in */the-super-lab/personal-skills/*) return 0 ;; esac
    done
  done
  return 1
}

# Personal skills go only on a machine whose profile is personal (walter-worker.json,
# ww/settings.py). --personal says so and is kept there. A machine that has
# the links from before the profile existed is taken as personal once.
personal_profile() {
  if [ "$PERSONAL" = 1 ]; then profile=$(py profile set)
  elif has_personal_links; then profile=$(py profile keep)
  else profile=$(py profile)
  fi || die "could not read the profile in $CW/walter-worker.json."
  if [ "$profile" = personal ]; then PERSONAL=1; else PERSONAL=0; fi
}

refresh_links() {
  linked=""
  no_links=""
  found=0
  for tool in opencode cursor; do
    if [ "$tool" = opencode ]; then has_opencode || continue; dest=$OPENCODE_SKILLS
    else has_cursor || continue; dest=$CURSOR_SKILLS; fi
    found=1
    LINKS_MADE=0
    LINKS_SKIPPED=0
    LINKS_FAILED=0
    LINKED=""
    mkdir -p "$dest" || die "cannot create $dest."
    unlink_ours "$dest"
    link_tree "$WW/skills" "$dest"
    link_tree "$TSL/skills" "$dest"
    link_tree "$TSL/import-skills" "$dest"
    [ "$PERSONAL" = 1 ] && link_tree "$TSL/personal-skills" "$dest"
    if [ "$LINKS_MADE" -gt 0 ]; then
      detail="$LINKS_MADE linked"
      if [ "$LINKS_FAILED" -gt 0 ]; then detail="$detail, $LINKS_FAILED failed"; fi
      if [ "$LINKS_SKIPPED" -gt 0 ]; then detail="$detail, $LINKS_SKIPPED left alone"; fi
      linked="$linked
  $dest ($detail)"
    elif [ "$LINKS_FAILED" -gt 0 ]; then
      detail="0 new links, $LINKS_FAILED failed"
      if [ "$LINKS_SKIPPED" -gt 0 ]; then detail="$detail, $LINKS_SKIPPED left alone"; fi
      no_links="$no_links
  $dest ($detail)"
    elif [ "$LINKS_SKIPPED" -gt 0 ]; then
      no_links="$no_links
  $dest (0 new links, $LINKS_SKIPPED left alone)"
    else
      no_links="$no_links
  $dest (0 new links, no candidate skills)"
    fi
  done
  if [ "$found" = 0 ]; then
    log "Neither opencode nor cursor was found (no opencode command, no ~/.config/opencode, no ~/.cursor); no skills linked."
  else
    if [ -n "$linked" ]; then log "Skills linked into:$linked"; fi
    if [ -n "$no_links" ]; then log "No new skill links:$no_links"; fi
  fi
  if [ -n "$SKIPPED" ]; then
    log "Left alone, because something that is not this script's link is already there (an older install may have copied it; remove it to get the link):$SKIPPED"
  fi
  if [ -n "$FAILED" ]; then
    log "Could not link or remove, because ln -s or rm failed:$FAILED"
  fi
}

register_plugin() {
  has_opencode || return 0
  py opencode-enabled true || die "could not set opencode.enabled in $CW/coworker.yaml."
  if [ ! -d "$PLUGIN_PATH" ]; then
    log "No opencode plugin at $PLUGIN_PATH; analytics plugin not registered."
    return 0
  fi
  mkdir -p "$OPENCODE_DIR"
  py plugin-add "$OPENCODE_CONFIG" "$PLUGIN_PATH" \
    || die "could not register the analytics plugin in $OPENCODE_CONFIG."
  log "opencode analytics plugin registered in $OPENCODE_CONFIG."
}

# The two options (DSGN-C). With the Claude Code plugin they come from the plugin.
set_options() {
  if plugin_installed; then
    log "The Claude Code walter-worker plugin is installed; set tracker_repo and cloud_llm with /plugin configure walter-worker@walter-worker."
    return 0
  fi
  current=$(py options-get) || die "could not read the options in $CW/coworker.yaml."
  tracker=${ARG_TRACKER-$(printf '%s\n' "$current" | sed -n 1p)}
  cloud=${ARG_CLOUD-$(printf '%s\n' "$current" | sed -n 2p)}
  if tty_ok; then
    if [ -z "${ARG_TRACKER+x}" ]; then
      log "tracker_repo: owner/repo of your private GitHub tracker; empty keeps the tracker in $CW/tracker/."
      printf 'tracker_repo [%s]: ' "$tracker" >/dev/tty
      read -r answer </dev/tty && [ -n "$answer" ] && tracker=$answer
    fi
    while [ -z "${ARG_CLOUD+x}" ]; do
      log "cloud_llm: off, deepseek or gemini. On sends session content to that provider when Haiku is unavailable."
      printf 'cloud_llm [%s]: ' "$cloud" >/dev/tty
      read -r answer </dev/tty && [ -n "$answer" ] && cloud=$answer
      valid_cloud "$cloud" && break
      log "Not one of off, deepseek, gemini."
      cloud=off
    done
  fi
  CLAUDE_PLUGIN_OPTION_TRACKER_REPO=$tracker CLAUDE_PLUGIN_OPTION_CLOUD_LLM=$cloud py options-set \
    || die "could not write the options to $CW/coworker.yaml."
  log "Options saved in $CW/coworker.yaml: tracker_repo=${tracker:-(none)} cloud_llm=$cloud."
}

model_note() {
  command -v claude >/dev/null 2>&1 && return 0
  cloud=$(py options-get | sed -n 2p)
  [ "$cloud" = off ] || return 0
  log "No claude command and cloud_llm is off: model features (memory extraction, summaries) are off on this machine (DSGN-D)."
}

do_install() {
  command -v git >/dev/null 2>&1 || die "git is needed; install git and run this again."
  make_folder
  if [ -d "$WW/.git" ] || [ -d "$TSL/.git" ]; then
    log "walter-worker is already in $SRC; updating it."
  fi
  fetch "$WW_REPO_URL" "$WW"
  fetch "$TSL_REPO_URL" "$TSL"
  build
  set_options
  personal_profile
  refresh_links
  register_plugin
  model_note
  log "Done. Update with: sh $WW/setup/opencode-cursor.sh update"
  log "Uninstall with:      sh $WW/setup/opencode-cursor.sh uninstall"
}

do_update() {
  command -v git >/dev/null 2>&1 || die "git is needed."
  [ -d "$WW/.git" ] && [ -d "$TSL/.git" ] || die "not installed: $SRC has no clones. Run install first."
  fetch "$WW_REPO_URL" "$WW"
  fetch "$TSL_REPO_URL" "$TSL"
  build
  personal_profile
  refresh_links
  register_plugin
  log "Updated."
}

# A list under its heading, at most ten lines of it; nothing for an empty one.
listed() {
  [ -n "$2" ] || return 0
  log "  $1:"
  printf '%s\n' "$2" | sed -n '1,10s/^/    /p'
  count=$(printf '%s\n' "$2" | wc -l)
  if [ "$count" -gt 10 ]; then log "    and $((count - 10)) more"; fi
}

# What is only in this clone and would be lost with it; prints nothing when there is nothing.
# What Python and Node.js leave there is not listed.
own_work() (
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR
  dir=$1
  # Without a .git of its own, git would answer for a repository around it.
  if [ -e "$dir/.git" ] \
    && files=$(git -C "$dir" status --porcelain --untracked-files=normal --ignored 2>/dev/null) \
    && commits=$(git -C "$dir" log --format='%h %s' HEAD --branches --reflog --not --remotes 2>/dev/null) \
    && unwatched=$(git -C "$dir" ls-files -v 2>/dev/null) \
    && stashes=$(git -C "$dir" stash list 2>/dev/null) \
    && trees=$(git -C "$dir" worktree list --porcelain 2>/dev/null); then
    listed "files that are changed or not in git" "$(printf '%s\n' "$files" | grep -vE \
      '^!! build/$|^(!!|[?][?]) (.*/)?(__pycache__/|node_modules/|[^/]*\.egg-info/|[^/]*\.pyc|\.DS_Store)$')"
    # A small letter: assume-unchanged. S: skip-worktree. Git says nothing about a change in them.
    listed "files that git was told not to watch" "$(printf '%s\n' "$unwatched" | LC_ALL=C sed -n 's/^[a-zS] //p')"
    listed "commits that are not pushed" "$commits"
    listed "stashes" "$stashes"
    listed "hooks" "$(find "$dir/.git/hooks" -type f ! -name '*.sample' 2>/dev/null)"
    listed "other worktrees that use it" "$(printf '%s\n' "$trees" | awk '
      /^worktree / { n++; tree[n] = substr($0, 10) }
      /^prunable/ { delete tree[n] }
      END { for (i = 2; i <= n; i++) if (i in tree) print tree[i] }')"
  else
    log "  git cannot read it, so nobody knows what is in it"
  fi
)

# Delete a clone, unless it holds work of the user's own. Of a link only the link goes.
remove_clone() {
  if [ -L "$1" ]; then rm -f "$1" || die "could not remove $1."; return 0; fi
  [ -e "$1" ] || return 0
  own=$(own_work "$1")
  if [ -z "$own" ]; then rm -rf "$1" || die "could not remove $1."; log "Removed $1."; return 0; fi
  log "Kept $1, because this is only there:"
  log "$own"
  log "  When you do not need it any more: rm -rf \"$1\""
}

do_uninstall() {
  unlink_ours "$OPENCODE_SKILLS"
  unlink_ours "$CURSOR_SKILLS"
  if [ -n "$FAILED" ]; then
    log "Some skill links were not removed, because rm failed:$FAILED"
  else
    log "Skill links removed from opencode and cursor."
  fi
  if [ -f "$OPENCODE_CONFIG" ]; then
    py plugin-remove "$OPENCODE_CONFIG" "$PLUGIN_PATH" \
      "$HOME/.ww/src/walter-worker/.opencode/coworker-analytics" \
      "$HOME/.coworker/src/walter-worker/.opencode/coworker-analytics" \
      || die "could not remove the analytics plugin from $OPENCODE_CONFIG."
    log "opencode analytics plugin removed from $OPENCODE_CONFIG."
  fi
  if [ -f "$CW/coworker.yaml" ]; then
    py opencode-enabled false || log "Could not set opencode.enabled to false in $CW/coworker.yaml."
  fi
  if [ -L "$SRC" ]; then
    rm -f "$SRC" || die "could not remove $SRC."
    log "Removed the link $SRC; what it leads to is left alone."
  elif [ -d "$SRC" ]; then
    remove_clone "$WW"
    remove_clone "$TSL"
    if ! rmdir "$SRC" 2>/dev/null; then
      for left in "$SRC"/* "$SRC"/.[!.]*; do
        case "$left" in "$WW"|"$TSL") continue ;; esac
        [ -e "$left" ] && log "Left alone, because this script did not put it there: $left"
      done
    fi
  fi
  log "Kept the rest of $CW (the program, your data, memory, analytics and settings). 'ww purge' deletes it."
}

cmd=${1:-}
[ $# -gt 0 ] && shift
PERSONAL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --personal) PERSONAL=1 ;;
    --tracker-repo) [ $# -ge 2 ] || { usage >&2; exit 2; }; ARG_TRACKER=$2; shift ;;
    --tracker-repo=*) ARG_TRACKER=${1#*=} ;;
    --cloud-llm) [ $# -ge 2 ] || { usage >&2; exit 2; }; ARG_CLOUD=$2; shift ;;
    --cloud-llm=*) ARG_CLOUD=${1#*=} ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done
if [ -n "${ARG_CLOUD+x}" ] && ! valid_cloud "$ARG_CLOUD"; then
  log "--cloud-llm must be off, deepseek or gemini." >&2
  exit 2
fi

case "$cmd" in
  install) do_install ;;
  update) do_update ;;
  uninstall) do_uninstall ;;
  -h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
