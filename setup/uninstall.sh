#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# walter-worker uninstall.sh — manifest-driven
# Reads install-manifest.json in our folder and removes exactly what install.sh
# recorded. User/third-party files and hook entries are never touched, and the
# folder with the user's data stays, with the link at its older name.
# install.sh knew the folder only as ~/.coworker, so what it wrote is looked for
# under that name; on a machine that moved, it is the link to ~/.ww.
# Option: --restore-pristine is still accepted, but restores nothing (see below).
# =============================================================================

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=src/ww/analytics/hooks/places.sh
source "$ROOT/src/ww/analytics/hooks/places.sh"
ww_dir=
ww_folder
OURS="~${ww_dir#"$HOME"}"
# Exported: the Python below reads the path from the environment. Written into its
# source, a home folder with a ' in its name broke it.
export MANIFEST="$ww_dir/install-manifest.json"

YELLOW='\033[1;33m'
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

warn()  { echo -e "${YELLOW}⚠${NC}  $*"; }
error() { echo -e "${RED}✗${NC} $*"; }
ok()    { echo -e "${GREEN}✓${NC} $*"; }
log()   { echo -e "${BLUE}→${NC} $*"; }

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Walter Worker — Uninstall"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# --restore-pristine copied the snapshot install.sh took (backups/pristine/)
# over the user's current settings.json and CLAUDE.md. Nothing takes that snapshot any
# more, and it was never pristine: other tools' hooks were already in it. So it brought
# stale hooks back and discarded later edits. Old instructions name the option, so it
# is accepted; it only warns, and the run goes on as without it.
if [[ "${1:-}" == "--restore-pristine" ]]; then
  warn "--restore-pristine does nothing now: the old snapshot in $OURS/backups/pristine/ is not restored."
fi

CLAUDE_SETTINGS="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
MIGRATE="$ROOT/src/ww/migrate.py"

# What the user should check by hand: skill folders and command files that the plugins
# now provide too, an old ~/.local/bin/coworker, hand-made services, the status line (DSGN-H).
by_hand() {
  local steps
  steps=$(python3 -I "$MIGRATE" by-hand "$ROOT" 2>/dev/null) || steps=""
  if [[ -n "$steps" ]]; then
    echo ""
    log "Check by hand:"
    echo "$steps"
  fi
}

# Before anything is removed: with a settings.json that cannot be read the hooks would
# stay, while their scripts went and the end said that all was done.
if [[ -f "$CLAUDE_SETTINGS" ]] && ! python3 -I "$MIGRATE" readable "$CLAUDE_SETTINGS"; then
  error "$CLAUDE_SETTINGS cannot be read as JSON. Nothing was changed. Repair it, then run this again."
  exit 1
fi

# Without a manifest, or with one written before schema_version, nothing proves which
# files are walter-worker's, so no file is removed. Only the old hooks are: a hook whose
# command runs a script in ~/.coworker/analytics/hooks/ or starts with `coworker `
# (src/ww/migrate.py, the same rule the plugin uses to find the old install).
# Everything else in settings.json stays, and the file is rewritten only when a hook
# goes. coworker.yaml, the user's data and a .env the user put there are never touched.
schema=legacy
if [[ -f "$MANIFEST" ]]; then
  schema=$(python3 -I - <<'PYTHON'
import json, os, sys

try:
    with open(os.environ["MANIFEST"], encoding="utf-8") as stream:
        manifest = json.load(stream)
except (OSError, ValueError):
    sys.exit("Invalid install manifest: cannot read JSON. Nothing was changed.")
if not isinstance(manifest, dict):
    sys.exit("Invalid install manifest: expected an object. Nothing was changed.")
if "schema_version" not in manifest:
    print("legacy")
elif manifest["schema_version"] == 2:
    print("v2")
else:
    sys.exit("Unsupported schema_version in install manifest. Nothing was changed.")
PYTHON
  ) || exit 1
fi
if [[ "$schema" == legacy ]]; then
  if [[ -f "$MANIFEST" ]]; then
    warn "$MANIFEST has no schema_version: it predates the fix that stopped it"
    echo "  claiming files walter-worker never wrote, so no file it lists is removed."
  else
    warn "No install manifest at $MANIFEST, so no file is removed."
  fi
  echo "  Only walter-worker's old hooks are removed from $CLAUDE_SETTINGS."
  read -rp "Continue? (y/n) [n]: " CONFIRM || CONFIRM=""
  [[ "${CONFIRM:-n}" != "y" && "${CONFIRM:-n}" != "Y" ]] && echo "Aborted." && exit 0
  ww_make_folder
  BACKUP_DIR="$ww_dir/backups/uninstall-$(date +%Y%m%d-%H%M%S)"
  if [[ -f "$CLAUDE_SETTINGS" ]]; then
    mkdir -p "$BACKUP_DIR"
    cp -p "$CLAUDE_SETTINGS" "$BACKUP_DIR/settings.json"
    ok "Backup saved to $BACKUP_DIR"
    echo ""
    log "Removing hook entries..."
    REMOVED=$(python3 -I "$MIGRATE" strip-hooks "$CLAUDE_SETTINGS") || { error "Could not read $CLAUDE_SETTINGS; nothing was changed."; exit 1; }
    if [[ -n "$REMOVED" ]]; then echo "$REMOVED"; else echo "  no old hook found; settings.json was not changed"; fi
  fi
  # The manifest is install.sh's own file, kept beside the backup: while it is here,
  # the plugin takes this machine for one with the old install.
  if [[ -f "$MANIFEST" ]]; then
    mkdir -p "$BACKUP_DIR"
    mv "$MANIFEST" "$BACKUP_DIR/install-manifest.json"
    ok "Old manifest moved to $BACKUP_DIR/install-manifest.json"
  fi
  by_hand
  echo ""
  echo "  The old hook scripts in $OURS/analytics/hooks/ were left in place; delete"
  echo "  them by hand once you no longer need them. Your data in $OURS/ stays."
  ok "Old hooks removed. Start a new session to use the plugin."
  exit 0
fi

echo ""
warn "This will remove AI coworker files and hook entries."
read -rp "Continue? (y/n) [n]: " CONFIRM || CONFIRM=""
CONFIRM="${CONFIRM:-n}"
[[ "$CONFIRM" != "y" && "$CONFIRM" != "Y" ]] && echo "Aborted." && exit 0

# Backup settings.json before mutation
if [[ -f "$CLAUDE_SETTINGS" ]]; then
  BACKUP_DIR="$ww_dir/backups/uninstall-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$BACKUP_DIR"
  cp "$CLAUDE_SETTINGS" "$BACKUP_DIR/settings.json"
  ok "Backup saved to $BACKUP_DIR"
fi

echo ""
log "Removing files..."

REMOVED_FILES=0
python3 -c "
import json, os, sys
m = json.load(open(os.environ['MANIFEST'], encoding='utf-8'))

# Manifest schema 1 claimed files by directory: everything under ~/.claude,
# ~/.opencode and ~/.coworker/analytics, which on a real machine is 27k+ paths
# including plugin caches, session transcripts and the analytics database the
# closing banner promises to keep. Removing from one of those destroys data
# this script exists to preserve, so refuse it and say what to do instead.
# Skipping is the safe direction: nothing is lost, and re-running install.sh
# regenerates the manifest in the current form.
if m.get('schema_version') != 2:
    print('  SKIPPED: this manifest has no schema_version, so it predates the')
    print('           fix that stopped it claiming files walter-worker never')
    print('           wrote, and may list files belonging to other tools.')
    print('           Nothing was removed. Run setup/install.sh to regenerate')
    print('           the manifest, then uninstall again.')
    sys.exit(0)

for f in m.get('files', []):
    p = os.path.normpath(f)
    if os.path.isfile(p) or os.path.islink(p):
        os.remove(p)
        print(f'  removed: {p}')
" > /tmp/.coworker-uninstall-$$ 2>/dev/null || true
cat /tmp/.coworker-uninstall-$$
# Counted here rather than in the loop: `python3 ... | while read` runs the
# loop in a subshell, so every increment was discarded and the closing banner
# could only say "at least those in manifest".
REMOVED_FILES=$(grep -c '^  removed: ' /tmp/.coworker-uninstall-$$ 2>/dev/null || true)
rm -f /tmp/.coworker-uninstall-$$

# Remove hook entries by command path
HOOKS_REMOVED=0
echo ""
log "Removing hook entries..."
if [[ -f "$CLAUDE_SETTINGS" ]]; then
  # What the manifest names, and what the plugin takes for an old hook: a manifest goes
  # stale, and a hook it does not name would keep firing.
  REMOVED=$(python3 -I "$MIGRATE" strip-hooks "$CLAUDE_SETTINGS" "$MANIFEST") \
    || { error "The hooks could not be removed from $CLAUDE_SETTINGS. The manifest stays, so you can run this again."; exit 1; }
  if [[ -n "$REMOVED" ]]; then echo "$REMOVED"; HOOKS_REMOVED=$(grep -c '^  removed hook: ' <<< "$REMOVED"); fi
fi

# Clean up owned directories
#
# Our folder is recorded as an owned dir, but it also holds data this script
# promises to keep: analytics/ is reported as "preserved", and backups/ holds
# the user's backups. Removing the directory whole deleted both, so the closing
# message was false.
echo ""
# Retire what the removal emptied. install.sh does this after its own prune;
# here nothing did, so 15 empty ~/.claude/skills/<name>/ survived uninstall,
# along with ~/.cursor/rules, ~/.opencode/instructions and the hooks dir —
# directories that still look installed to anything listing them.
python3 -c "
import json, os
m = json.load(open(os.environ['MANIFEST'], encoding='utf-8'))
# Strictly *below* these, never the roots themselves: ~/.claude/skills and
# friends are standard locations, empty or not.
TREES = [os.path.normpath(os.path.expanduser(p)) for p in (
    '~/.claude/skills', '~/.claude/commands', '~/.cursor/rules',
    '~/.cursor/skills', '~/.opencode/instructions',
    '~/.config/opencode/skills/walter-worker',
    '~/.config/opencode/skills/the-super-lab',
    '~/.config/opencode/skills/the-super-lab-personal',
    '~/.coworker/analytics/hooks', '~/.ww/analytics/hooks',
)]
def inside(p):
    return any(p.startswith(t + os.sep) for t in TREES)

n = 0
parents = {os.path.dirname(os.path.normpath(f)) for f in m.get('files', [])}
for p in sorted(parents, key=len, reverse=True):
    cur = p
    while inside(cur):
        try:
            if not os.path.isdir(cur) or os.listdir(cur):
                break
            os.rmdir(cur)
        except OSError:
            break
        n += 1
        cur = os.path.dirname(cur)
if n:
    print(f'  removed {n} emptied directory(ies)')
" 2>/dev/null || true

log "Cleaning directories..."
python3 -c "
import json, shutil, os
m = json.load(open(os.environ['MANIFEST'], encoding='utf-8'))
# Our folder is never emptied, by either name, even when an older manifest lists it as owned.
# It holds coworker.yaml, the memory graph and maybe a .env of the user's (not
# read by coworker: API keys come from the environment only), none of which
# install.sh writes; emptying it everywhere but analytics/ and backups/ deleted
# all of them. What install.sh does write there is claimed file by file
# and was removed by the file pass above.
KEEP = [os.path.normpath(os.path.expanduser(p)) for p in ('~/.ww', '~/.coworker')]
for d in reversed(sorted(m.get('owned_dirs', []))):
    d = os.path.normpath(d)
    if any(k == d or k.startswith(d + os.sep) for k in KEEP) or not os.path.isdir(d):
        continue
    try:
        shutil.rmtree(d)
        print(f'  removed dir: {d}')
    except OSError:
        pass  # permission issue — leave it
" 2>/dev/null || warn "Partial directory cleanup — some items may remain."

# The manifest is install.sh's own file. It used to go with the rest of
# our folder; now that the directory is kept, remove it by name.
rm -f "$MANIFEST"
by_hand

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
ok "Uninstall complete!"
echo "   Files removed    : $REMOVED_FILES"
echo "   Hook entries     : $HOOKS_REMOVED removed from settings.json"
echo "   Analytics data   : $OURS/analytics/ (preserved — delete manually)"
echo ""
