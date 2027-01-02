#!/usr/bin/env bats

# Tests for uninstall.sh — manifest-driven removal.
#
# ~/.coworker holds data the script must keep: the analytics database, the
# backups, and the user's own .env, coworker.yaml and memory graph. Only the
# files install.sh claimed by name may be removed from it. setup() still lists
# ~/.coworker as an owned dir, the way manifests written before the fix did, so
# every test also covers a machine that installed with an older release.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME/.claude"
  mkdir -p "$HOME/.coworker/backups/pristine"
  mkdir -p "$HOME/.coworker/analytics"
  mkdir -p "$HOME/.coworker/scripts"

  # Data the closing message promises to preserve
  echo 'fake-db' > "$HOME/.coworker/analytics/analytics.db"
  echo '{"pristine":true}' > "$HOME/.coworker/backups/pristine/settings.json"
  echo '# pristine claude md' > "$HOME/.coworker/backups/pristine/CLAUDE.md"

  # Files install.sh would have created
  echo 'x' > "$HOME/.coworker/scripts/thing.sh"
  echo '{"user":"edited-after-install"}' > "$HOME/.claude/settings.json"

  # The user's own data under ~/.coworker; install.sh never writes these.
  mkdir -p "$HOME/.coworker/memory"
  echo 'ANTHROPIC_API_KEY=user-secret' > "$HOME/.coworker/.env"
  # opencode on: these tests cover the OpenCode steps, which run only where it is turned on.
  printf 'install_mode: global\nopencode:\n  enabled: true\n' > "$HOME/.coworker/coworker.yaml"
  echo '{"nodes":[]}' > "$HOME/.coworker/memory/graph.json"

  python3 -c "
import json, os
json.dump({'schema_version': 2,
           'files': [os.path.expanduser('~/.coworker/scripts/thing.sh')],
           'hook_commands': [],
           'owned_dirs': [os.path.expanduser('~/.coworker')]},
          open(os.path.expanduser('~/.coworker/install-manifest.json'), 'w'))
"

  export REPO_ROOT
  REPO_ROOT="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)"
}

teardown() {
  rm -rf "$TEST_TMP"
}

@test "preserves analytics data it claims to preserve" {
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]

  # The closing banner says analytics is "preserved — delete manually".
  [ -f "$HOME/.coworker/analytics/analytics.db" ]
}

@test "removes files install.sh created" {
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]

  [ ! -f "$HOME/.coworker/scripts/thing.sh" ]
  [ ! -f "$HOME/.coworker/install-manifest.json" ]
}

# walter-worker TST-BX
@test "the uninstaller says where the private files are and renames none" {
  mkdir -p "$HOME/project/app"
  printf 'projects:\n- name: app\n  local_path: %s\n' "$HOME/project/app" > "$HOME/.coworker/project.yaml"
  echo mine > "$HOME/project/app/AGENTS.local.md"
  echo above > "$HOME/project/AGENTS.local.md"
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]
  [[ "$output" == *"no agent reads them by itself"*"$HOME/project/app/AGENTS.local.md"*"$HOME/project/AGENTS.local.md"* ]]
  [[ "$output" == *"under the name CLAUDE.local.md, and a file of that name hides AGENTS.md"* ]]
  [ "$(cat "$HOME/project/app/AGENTS.local.md")" = mine ] && [ ! -e "$HOME/project/app/CLAUDE.local.md" ]
}

# walter-worker TST-CL
@test "the uninstaller names the user's own AGENTS.md" {
  mkdir -p "$HOME/project/app" "$HOME/project/mine" "$HOME/project/plain"
  git -C "$HOME/project/app" init -q
  git -C "$HOME/project/plain" init -q
  printf 'projects:\n- name: app\n  local_path: %s\n  kind: company\n- name: mine\n  local_path: %s\n  kind: personal\n- name: plain\n  local_path: %s\n' \
    "$HOME/project/app" "$HOME/project/mine" "$HOME/project/plain" > "$HOME/.coworker/project.yaml"
  echo team > "$HOME/project/app/CLAUDE.md"
  echo own > "$HOME/project/app/AGENTS.md"
  echo shared > "$HOME/project/mine/AGENTS.md"
  echo own > "$HOME/project/plain/AGENTS.md"
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]
  # In every project in git, of any kind (ARD-AM); outside git an AGENTS.md is no file that a pull can take
  [[ "$output" == *"Your own AGENTS.md files stay too, and git still ignores them."*"Codex and OpenCode find only the sentence"*"$HOME/project/app/AGENTS.md"* ]]
  [[ "$output" == *"$HOME/project/plain/AGENTS.md"* ]]
  [[ "$output" != *"$HOME/project/mine/AGENTS.md"* ]]
  [ "$(cat "$HOME/project/app/AGENTS.md")" = own ]
}

@test "a failed removal keeps the manifest for retry and still attempts later files" {
  [ "$(id -u)" -ne 0 ] || skip "root can remove files in a read-only directory"
  first="$HOME/.coworker/scripts/thing.sh"
  second="$HOME/.coworker/second"
  manifest="$HOME/.coworker/install-manifest.json"
  touch "$second"
  python3 - "$manifest" "$first" "$second" <<'PYTHON'
import json, sys
with open(sys.argv[1], "w") as stream:
    json.dump({"schema_version": 2, "files": sys.argv[2:], "owned_dirs": []}, stream)
PYTHON
  chmod u-w "$HOME/.coworker/scripts"
  run bash "$REPO_ROOT/setup/uninstall.sh" <<< y
  chmod u+w "$HOME/.coworker/scripts"
  [ "$status" -ne 0 ]
  [[ "$output" == *"$first"* && "$output" != *"Uninstall complete"* ]]
  [ -f "$first" ]
  [ ! -f "$second" ]
  [ -f "$manifest" ]

  run bash "$REPO_ROOT/setup/uninstall.sh" <<< y
  [ "$status" -eq 0 ]
  [ ! -f "$first" ]
  [ ! -f "$manifest" ]
}

@test "restore-pristine no longer copies the old snapshot over settings.json" {
  # Nothing takes the snapshot any more and it was never pristine: other tools'
  # hooks were already in it. Copying it back brought stale hooks in and discarded
  # later edits. The option is still accepted, warns, and the normal path runs,
  # which removes only walter-worker's own hooks.
  cat > "$HOME/.claude/settings.json" << 'JSONEOF'
{"user": "edited-after-install", "hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "coworker memory capture"}, {"type": "command", "command": "echo OTHER-TOOL"}]}]}}
JSONEOF
  echo '# my claude md' > "$HOME/.claude/CLAUDE.md"
  # The snapshot's list of files that did not exist before the install: not deleted either.
  echo "$HOME/.claude/CLAUDE.md" > "$HOME/.coworker/backups/pristine/absent.txt"

  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh' --restore-pristine"
  [ "$status" -eq 0 ]
  [[ "$output" == *"--restore-pristine"*"is not restored"* ]]
  [[ "$output" == *"~/.coworker/backups/pristine/"* ]]
  [[ "$output" == *"Uninstall complete"* ]]

  [ -f "$HOME/.coworker/backups/pristine/settings.json" ]
  [ "$(cat "$HOME/.claude/CLAUDE.md")" = "# my claude md" ]
  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
print(cfg.get('user'), cfg.get('pristine'), [h['command'] for g in cfg['hooks']['Stop'] for h in g['hooks']])
"
  [ "$output" = "edited-after-install None ['echo OTHER-TOOL']" ]
}

@test "restore-pristine without a manifest gives the same warning and restores nothing" {
  rm "$HOME/.coworker/install-manifest.json"
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh' --restore-pristine"
  [ "$status" -eq 0 ]
  [[ "$output" == *"--restore-pristine"*"is not restored"* ]]
  run cat "$HOME/.claude/settings.json"
  [[ "$output" == *"edited-after-install"* ]]
}

@test "aborts without confirmation" {
  run bash -c "echo n | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]

  [ -f "$HOME/.coworker/analytics/analytics.db" ]
  [ -f "$HOME/.coworker/scripts/thing.sh" ]
}

@test "a pre-schema_version manifest: no file is removed, only the old hooks (DSGN-H)" {
  # A manifest with no schema_version stands in for every machine that
  # installed before the fix: the file on disk still claims ~/.claude/plugins,
  # session transcripts and the analytics database, so no file it lists may go.
  # The old hooks are walter-worker's by their command alone, so they do go:
  # install.sh, which the old message sent the user to, no longer exists.
  mkdir -p "$HOME/.claude/skills/foreign-tool"
  echo 'foreign' > "$HOME/.claude/skills/foreign-tool/SKILL.md"
  cat > "$HOME/.claude/settings.json" << 'JSONEOF'
{"hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "coworker memory capture"}, {"type": "command", "command": "echo MY-OWN"}]}]}}
JSONEOF
  python3 -c "
import json, os
json.dump({'files': [os.path.expanduser('~/.claude/skills/foreign-tool/SKILL.md')],
           'hook_commands': ['coworker memory capture'],
           'owned_dirs': [os.path.expanduser('~/.coworker')]},
          open(os.path.expanduser('~/.coworker/install-manifest.json'), 'w'))
"

  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]
  [[ "$output" == *"removed hook: coworker memory capture"* ]]
  [[ "$output" != *"install.sh to"* ]]

  [ -f "$HOME/.claude/skills/foreign-tool/SKILL.md" ]
  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
print([h['command'] for g in cfg['hooks']['Stop'] for h in g['hooks']])
"
  [ "$output" = "['echo MY-OWN']" ]
  [ -f "$HOME/.coworker/analytics/analytics.db" ]
  [ -f "$HOME/.coworker/.env" ]
  [ -f "$HOME/.coworker/scripts/thing.sh" ]
  # The manifest is kept, beside the settings.json backup, out of the plugin's way.
  [ ! -f "$HOME/.coworker/install-manifest.json" ]
  ls "$HOME"/.coworker/backups/uninstall-*/install-manifest.json
}

@test "uninstall keeps the user's data in ~/.coworker" {
  # ~/.coworker was emptied of everything but analytics/ and backups/, which
  # deleted the user's API keys, coworker.yaml and memory graph — none of which
  # install.sh writes. setup() lists ~/.coworker as owned, as old manifests do.
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]

  [ -f "$HOME/.coworker/.env" ]
  [ -f "$HOME/.coworker/coworker.yaml" ]
  [ -f "$HOME/.coworker/memory/graph.json" ]
  # The claimed file and the manifest itself still go.
  [ ! -f "$HOME/.coworker/scripts/thing.sh" ]
  [ ! -f "$HOME/.coworker/install-manifest.json" ]
}

@test "uninstall rewrites settings.json through a temp file and keeps its mode" {
  # The hook pass used to dump settings.json in place: an interrupted run left
  # it empty, and a file the user had made private came back world-readable.
  echo '{"hooks":{"Stop":[{"matcher":"","hooks":[{"type":"command","command":"coworker state-update"}]}]},"model":"keep-me"}' > "$HOME/.claude/settings.json"
  chmod 600 "$HOME/.claude/settings.json"
  # A second name for the same file: a rename leaves it holding the old
  # content, an in-place write changes it too.
  ln "$HOME/.claude/settings.json" "$TEST_TMP/before.json"

  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]

  grep -q 'coworker state-update' "$TEST_TMP/before.json"
  # GNU stat first, then BSD stat (macOS).
  [ "$(stat -c %a "$HOME/.claude/settings.json" 2>/dev/null || stat -f %Lp "$HOME/.claude/settings.json")" = "600" ]
  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
print(cfg.get('model'), 'hooks' in cfg)
"
  [ "$output" = "keep-me False" ]
  [ -z "$(ls "$HOME/.claude" | grep -v '^settings.json$')" ]
}

# TST-AD: after the move ~/.coworker is a link to ~/.ww, and the manifest still says the older name.
move_the_folder() {
  mv "$HOME/.coworker" "$HOME/.ww"
  touch "$HOME/.ww/.walter-worker"
  ln -s .ww "$HOME/.coworker"
}

@test "after the move uninstall removes its files and keeps the folder, the link and the data" {
  move_the_folder
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]
  [ "$(readlink "$HOME/.coworker")" = .ww ]
  [ -f "$HOME/.ww/.walter-worker" ]
  [ -f "$HOME/.ww/.env" ]
  [ -f "$HOME/.ww/analytics/analytics.db" ]
  [ -f "$HOME/.ww/memory/graph.json" ]
  [ ! -f "$HOME/.ww/scripts/thing.sh" ]
  [ ! -f "$HOME/.ww/install-manifest.json" ]
}

@test "a manifest that owns ~/.ww does not empty it" {
  move_the_folder
  sed -i.bak 's|/\.coworker"\]|/.ww"]|' "$HOME/.ww/install-manifest.json"
  grep -q '/\.ww"\]' "$HOME/.ww/install-manifest.json"
  run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
  [ "$status" -eq 0 ]
  [ -f "$HOME/.ww/.env" ]
  [ -f "$HOME/.ww/memory/graph.json" ]
  [ "$(readlink "$HOME/.coworker")" = .ww ]
}

@test "a settings.json that cannot be read: nothing is removed, with either manifest" {
  # The files went first, and only then did the script find the hooks unreachable;
  # with an old manifest it even said that the hooks were removed.
  echo '{ broken' > "$HOME/.claude/settings.json"
  for version in 2 1; do
    python3 - "$version" << 'PYEOF'
import json, os, sys
path = os.path.expanduser('~/.coworker/install-manifest.json')
held = json.load(open(path))
held['schema_version'] = int(sys.argv[1])
json.dump(held, open(path, 'w'))
PYEOF
    run bash -c "echo y | bash '$REPO_ROOT/setup/uninstall.sh'"
    [ "$status" -eq 1 ]
    [[ "$output" == *"Nothing was changed"* ]]
    [ -f "$HOME/.coworker/scripts/thing.sh" ]
    [ -f "$HOME/.coworker/install-manifest.json" ]
    [ "$(cat "$HOME/.claude/settings.json")" = "{ broken" ]
  done
}

@test "uninstall works in a home folder with an apostrophe, and keeps the user's own entries as written" {
  mv "$HOME" "$TEST_TMP/o'neil"
  export HOME="$TEST_TMP/o'neil"
  cat > "$HOME/.claude/settings.json" << 'JSONEOF'
{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "named-in-manifest"}, {"type": "command", "command": "echo 你好"}]}], "Odd": [{"matcher": "mine"}]}}
JSONEOF
  python3 - << 'PYEOF'
import json, os
home = os.path.expanduser('~')
json.dump({'schema_version': 2, 'files': [home + '/.coworker/scripts/thing.sh'],
           'hook_commands': ['named-in-manifest'], 'owned_dirs': []},
          open(home + '/.coworker/install-manifest.json', 'w'))
PYEOF
  run bash -c 'echo y | bash "$REPO_ROOT/setup/uninstall.sh"'
  [ "$status" -eq 0 ]
  [[ "$output" == *"1 removed from settings.json"* ]]
  [ ! -f "$HOME/.coworker/scripts/thing.sh" ]
  grep -q 'echo 你好' "$HOME/.claude/settings.json"
  grep -q '"matcher": "mine"' "$HOME/.claude/settings.json"
  run grep -q 'named-in-manifest' "$HOME/.claude/settings.json"
  [ "$status" -eq 1 ]
}

@test "unsupported and malformed manifests stay in place even with confirmation" {
  manifest="$HOME/.coworker/install-manifest.json"
  for input in '{"schema_version":3}' '{' '[]'; do
    printf '%s' "$input" > "$manifest"
    run bash "$REPO_ROOT/setup/uninstall.sh" <<< y
    [ "$status" -ne 0 ]
    if [[ "$input" == *schema_version* ]]; then
      [[ "$output" == *"Unsupported schema_version"* ]]
    else
      [[ "$output" == *"Invalid install manifest"* ]]
    fi
    [ "$(cat "$manifest")" = "$input" ]
    [ -f "$HOME/.coworker/scripts/thing.sh" ]
  done
}
