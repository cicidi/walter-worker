#!/usr/bin/env bats

# Tests for install.sh — CLAUDE.md creation, skill source, install modes

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME/.claude"
  mkdir -p "$HOME/.config/opencode/skills"
  # These tests cover the OpenCode steps, which run only where it is turned on.
  mkdir -p "$HOME/.coworker" && printf 'opencode:\n  enabled: true\n' > "$HOME/.coworker/coworker.yaml"

  # the-super-lab is the skill source install.sh reads; it no longer clones
  # anything, so a fake checkout at the default location stands in for it.
  SUPERLAB="$HOME/project/the-super-lab"
  _fake_skill "$SUPERLAB/skills/skill-create" skill-create
  _fake_skill "$SUPERLAB/skills/tdd" tdd
  _fake_skill "$SUPERLAB/personal-skills/personal-skill" personal-skill

  # Mock git — install.sh still pulls the-super-lab
  mkdir -p "$TEST_TMP/bin"
  cat > "$TEST_TMP/bin/git" << 'GITEOF'
#!/usr/bin/env bash
case "$1" in
  pull)
    echo "Already up to date."
    ;;
  -C)
    shift
    "$@"
    ;;
  *)
    exit 0
    ;;
esac
GITEOF
  chmod +x "$TEST_TMP/bin/git"
  export PATH="$TEST_TMP/bin:$PATH"

  # Mock coworker CLI
  cat > "$TEST_TMP/bin/coworker" << 'COEOF'
#!/usr/bin/env bash
exit 0
COEOF
  chmod +x "$TEST_TMP/bin/coworker"

  # Set up repo root pointing to the real install.sh
  export REPO_ROOT
  REPO_ROOT="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)"
}

teardown() {
  rm -rf "$TEST_TMP"
}

# Minimal skill in the the-super-lab shape install.sh indexes.
_fake_skill() {
  mkdir -p "$1"
  cat > "$1/SKILL.md" << SKEOF
---
name: $2
description: Use when testing install.sh
license: MIT
compatibility: opencode
metadata:
  triggers:
    - $2
---
# $2
SKEOF
}

# =============================================================================
# Test: Global CLAUDE.md creation
# =============================================================================
@test "creates global CLAUDE.md when missing" {
  rm -f "$HOME/.claude/CLAUDE.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/CLAUDE.md" ]
  # Assert against text the current template actually contains. These used to
  # name older wording ("Question Requirement"), which the template no longer
  # has, so the checks had been failing on stale strings.
  grep -q "Ask and Confirm Before Coding" "$HOME/.claude/CLAUDE.md"
  grep -q "Act when you are over 80% confident" "$HOME/.claude/CLAUDE.md"
}

@test "a created CLAUDE.md gets a merge base, claimed for uninstall" {
  rm -f "$HOME/.claude/CLAUDE.md" "$HOME/.coworker/claude-md-base.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # The base is the template as written, so the next upgrade can tell the
  # user's edits from the template's (three-way merge).
  cmp "$HOME/.claude/CLAUDE.md" "$HOME/.coworker/claude-md-base.md"
  grep -q '/.coworker/claude-md-base.md' "$HOME/.coworker/install-manifest.json"
}

@test "an existing CLAUDE.md gets no merge base from install" {
  echo "Custom content" > "$HOME/.claude/CLAUDE.md"
  rm -f "$HOME/.coworker/claude-md-base.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -f "$HOME/.coworker/claude-md-base.md" ]
}

@test "preserves existing global CLAUDE.md" {
  echo "Custom content" > "$HOME/.claude/CLAUDE.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  grep -q "Custom content" "$HOME/.claude/CLAUDE.md"
}

# =============================================================================
# Test: skill source
# =============================================================================
@test "with OpenCode off, nothing is written for OpenCode" {
  rm "$HOME/.coworker/coworker.yaml"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ ! -e "$HOME/.config/opencode/skills/the-super-lab" ]
  [ ! -e "$HOME/.config/opencode/skills/walter-worker" ]
  [ ! -e "$HOME/.opencode/instructions" ]
}

@test "deploys the-super-lab skills to the three harnesses" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # install.sh reads the-super-lab in place and deploys it; it does not clone.
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ -f "$HOME/.config/opencode/skills/the-super-lab/skill-create/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/skill-create/SKILL.md" ]
}

@test "deploys personal-skills to the three harnesses" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/personal-skill/SKILL.md" ]
  [ -f "$HOME/.config/opencode/skills/the-super-lab-personal/personal-skill/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/personal-skill/SKILL.md" ]
}

@test "deploys import-skills to the three harnesses, licence included" {
  _fake_skill "$SUPERLAB/import-skills/imported" imported
  echo "Copyright (c) someone else" > "$SUPERLAB/import-skills/imported/LICENSE"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/imported/LICENSE" ]
  [ -f "$HOME/.cursor/skills/imported/LICENSE" ]
  [ -f "$HOME/.claude/skills/imported/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/imported/SKILL.md" ]
  [ -f "$HOME/.config/opencode/skills/the-super-lab/imported/SKILL.md" ]

  # Dropped from the source: retired like any other the-super-lab skill.
  rm -rf "$SUPERLAB/import-skills/imported"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.claude/skills/imported" ]
  [ ! -e "$HOME/.cursor/skills/imported" ]
  [ ! -L "$HOME/.config/opencode/skills/the-super-lab/imported" ]
}

@test "a skill moved from skills/ to import-skills/ stays installed" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  mkdir -p "$SUPERLAB/import-skills"
  mv "$SUPERLAB/skills/tdd" "$SUPERLAB/import-skills/tdd"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/tdd/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/tdd/SKILL.md" ]
  [ "$(readlink "$HOME/.config/opencode/skills/the-super-lab/tdd")" = "$SUPERLAB/import-skills/tdd" ]
}

@test "a skill folder linked to a source that has moved is deployed again" {
  mkdir -p "$SUPERLAB/import-skills" "$HOME/.cursor/skills" "$HOME/.claude/skills"
  ln -s "$SUPERLAB/skills/tdd" "$HOME/.cursor/skills/tdd"
  ln -s "$SUPERLAB/skills/tdd" "$HOME/.claude/skills/tdd"
  mv "$SUPERLAB/skills/tdd" "$SUPERLAB/import-skills/tdd"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/tdd/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/tdd/SKILL.md" ]
}

@test "a claimed link that became a folder is not pruned with the folder" {
  mkdir -p "$SUPERLAB/import-skills" "$HOME/.cursor/skills"
  ln -s "$SUPERLAB/skills/tdd" "$HOME/.cursor/skills/tdd"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -L "$HOME/.cursor/skills/tdd" ]
  mv "$SUPERLAB/skills/tdd" "$SUPERLAB/import-skills/tdd"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.cursor/skills/tdd/SKILL.md" ]
}

@test "finds the-super-lab in the <name>-worktrees layout (#57)" {
  mkdir -p "$HOME/project/the-super-lab-worktrees"
  mv "$SUPERLAB" "$HOME/project/the-super-lab-worktrees/the-super-lab"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # The fake checkout has no .git, so the installer names it "using it as-is".
  [[ "$output" == *"at $HOME/project/the-super-lab-worktrees/the-super-lab"* ]]
  [[ "$output" != *"the-super-lab not found"* ]]
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
}

@test "THE_SUPER_LAB_DIR still overrides both default locations" {
  _fake_skill "$TEST_TMP/elsewhere/skills/only-here" only-here
  THE_SUPER_LAB_DIR="$TEST_TMP/elsewhere" run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/only-here/SKILL.md" ]
  [ ! -e "$HOME/.claude/skills/skill-create" ]
}

@test "deploys a shared folder of standards that has no SKILL.md" {
  mkdir -p "$SUPERLAB/skills/spec-html-standard" "$SUPERLAB/skills/no-markdown"
  echo "rule v1" > "$SUPERLAB/skills/spec-html-standard/SPEC-HTML-STANDARD.md"
  echo "data" > "$SUPERLAB/skills/no-markdown/data.txt"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [[ "$output" == *"and 1 shared folder(s)"* ]]
  [ -f "$HOME/.claude/skills/spec-html-standard/SPEC-HTML-STANDARD.md" ]
  [ -f "$HOME/.cursor/skills/spec-html-standard/SPEC-HTML-STANDARD.md" ]
  [ -f "$HOME/.config/opencode/skills/the-super-lab/spec-html-standard/SPEC-HTML-STANDARD.md" ]
  # A folder with neither SKILL.md nor .md files is not deployed.
  [ ! -e "$HOME/.claude/skills/no-markdown" ]

  # The next install refreshes the copy instead of leaving it stale.
  echo "rule v2" > "$SUPERLAB/skills/spec-html-standard/SPEC-HTML-STANDARD.md"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ "$(cat "$HOME/.claude/skills/spec-html-standard/SPEC-HTML-STANDARD.md")" = "rule v2" ]
}

@test "a skill directory symlinked back to the source does not abort the install" {
  # The SDD installer symlinks spec-write and spec-review from ~/.claude/skills
  # back into the-super-lab so edits are live. cp reports "same file" there and
  # exits 1, which under set -e aborted the whole install part-way through the
  # skill loop — before the hooks and manifest steps ran.
  mkdir -p "$HOME/.claude/skills"
  ln -s "$SUPERLAB/skills/skill-create" "$HOME/.claude/skills/skill-create"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -L "$HOME/.claude/skills/skill-create" ]
  [ -f "$SUPERLAB/skills/skill-create/SKILL.md" ]

  # The manifest must claim the link, not the files it resolves to: an
  # uninstall that walked through would delete the source skill.
  run python3 -c "
import json, os
m = json.load(open(os.path.expanduser('~/.coworker/install-manifest.json')))
src = '$SUPERLAB/skills/skill-create/SKILL.md'
print(src in m.get('files', []))
"
  [ "$output" = "False" ]
}

# =============================================================================
# Test: Global install mode
# =============================================================================
@test "installs to global Claude Code directory" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -d "$HOME/.claude/commands" ]
}

# =============================================================================
# Test: Project install mode
# =============================================================================
@test "installs to project Claude Code directory" {
  local project_dir="$TEST_TMP/myproject"
  mkdir -p "$project_dir"

  run bash "$REPO_ROOT/setup/install.sh" --project "$project_dir" <<< $'0'
  [ "$status" -eq 0 ]
  [ -d "$project_dir/.claude/commands" ]
}

# =============================================================================
# Test: the core init skill is always installed
# =============================================================================
@test "always installs the core init skill" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # Was named coworker-meta-setup-coworker before the skill consolidation; the
  # file it points at was dropped from the repo at the same time, so this
  # assertion was failing on a name that no longer existed either way.
  [ -f "$HOME/.claude/commands/init.md" ]
}

# =============================================================================
# Test: Skill selection — none (default)
# =============================================================================
@test "installs no extra skills when none selected" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # Only the core skill should be installed
  [ -f "$HOME/.claude/commands/init.md" ]
  run ls "$HOME/.claude/commands/"
  # Should have exactly 1 file
  [ "${#lines[@]}" -eq 1 ]
}

# =============================================================================
# Test: Skill selection — all
# =============================================================================
@test "installs all skills when 'all' selected" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'1'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/commands/init.md" ]
  [ -f "$HOME/.claude/commands/dashboard.md" ]
  # the-super-lab skills arrive as skills, never also as commands.
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ ! -e "$HOME/.claude/commands/skill-create.md" ]
  [ ! -e "$HOME/.claude/commands/tdd.md" ]
}

# =============================================================================
# Test: Skill upgrade (existing file updated)
# =============================================================================
@test "updates existing skill when source changed" {
  # Install first time
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  # Modify the installed file to simulate an old version
  echo "old content" > "$HOME/.claude/commands/init.md"

  # Re-install — should update
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  ! grep -q "old content" "$HOME/.claude/commands/init.md"
}

# =============================================================================
# Test: Skill skips when identical
# =============================================================================
@test "skips already up-to-date skills" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  # Re-install — should skip
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  echo "$output" | grep -q "Skipped"
}

# =============================================================================
# Test: Invalid install choice fails gracefully
# =============================================================================
@test "handles invalid mode choice gracefully" {
  run bash "$REPO_ROOT/setup/install.sh" <<< $'99'
  [ "$status" -ne 0 ]
}

@test "manifest never claims claude-tmux-config's statusline files" {
  # The exclusion used a trailing slash, so it matched only the (empty)
  # statusline/ directory while the three files beside it were claimed anyway -
  # and uninstall.sh removes every file the manifest lists.
  mkdir -p "$HOME/.claude/statusline"
  echo 'x' > "$HOME/.claude/statusline-command.sh"
  echo 'x' > "$HOME/.claude/statusline-command.sh.bak"
  echo 'x' > "$HOME/.claude/wrap-statusline.py"
  echo 'x' > "$HOME/.claude/statusline/inner.sh"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
m = json.load(open(os.path.expanduser('~/.coworker/install-manifest.json')))
print(len([f for f in m.get('files', []) if 'statusline' in f]))
"
  [ "$output" = "0" ]
}

@test "manifest still records ordinary claude files" {
  # The guard must not have grown so wide it stops tracking anything.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
m = json.load(open(os.path.expanduser('~/.coworker/install-manifest.json')))
print('yes' if any(f.endswith('CLAUDE.md') for f in m.get('files', [])) else 'no')
"
  [ "$output" = "yes" ]
}

@test "on-correction.py is registered as a UserPromptSubmit hook" {
  # install.sh copied this file into the hooks dir but never wired it to an
  # event. The author's machine had it hand-registered, so the correction
  # detector worked there and for nobody else: a fresh install silently lost
  # the first stage of the self-heal loop.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
cmds = [h.get('command', '')
        for groups in cfg.get('hooks', {}).values() if isinstance(groups, list)
        for g in groups if isinstance(g, dict)
        for h in (g.get('hooks') or []) if isinstance(h, dict)]
print('\n'.join(c for c in cmds if 'on-correction.py' in c))
"
  [[ "$output" == *"on-correction.py"* ]]
}

@test "no shipped on-* hook is left unregistered" {
  # Guards the whole class rather than the one instance: the hooks dir and the
  # registration list are maintained separately, so a hook can be added to one
  # and forgotten in the other. common.sh is a sourced helper, not an event
  # hook, which is why the glob is on-* rather than *.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import glob, json, os
home = os.path.expanduser('~')
shipped = sorted(os.path.basename(p) for p in glob.glob(home + '/.coworker/analytics/hooks/on-*'))
cfg = json.load(open(home + '/.claude/settings.json'))
registered = ' '.join(
    h.get('command', '')
    for groups in cfg.get('hooks', {}).values() if isinstance(groups, list)
    for g in groups if isinstance(g, dict)
    for h in (g.get('hooks') or []) if isinstance(h, dict))
print('\n'.join(s for s in shipped if s not in registered))
"
  [ -z "$output" ]
}

@test "does not register an OpenCode plugin path that does not exist" {
  # .opencode/ is gitignored and its plugin sources were removed from the repo,
  # so a fresh clone has no .opencode/coworker-analytics. install.sh registered
  # the path unconditionally, writing an entry pointing at nothing into the
  # user's OpenCode config — which OpenCode then failed to load.
  #
  # Build a stand-in repo without .opencode/ to stand in for that clone.
  local fake="$TEST_TMP/fake-repo"
  mkdir -p "$fake"
  cp -r "$REPO_ROOT/setup" "$fake/setup"
  cp -r "$REPO_ROOT/skills" "$fake/skills"
  cp -r "$REPO_ROOT/src" "$fake/src"

  mkdir -p "$HOME/.config/opencode"
  echo '{"plugin": []}' > "$HOME/.config/opencode/config.json"

  run bash "$fake/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.config/opencode/config.json')))
bogus = [p for p in cfg.get('plugin', []) if not os.path.isdir(p)]
print('bogus=' + ','.join(bogus))
"
  [ "$output" = "bogus=" ]
}

@test "still registers the OpenCode plugin when it is present" {
  # The guard must not switch the feature off for a checkout that does have it.
  local fake="$TEST_TMP/fake-repo2"
  mkdir -p "$fake/.opencode/coworker-analytics"
  cp -r "$REPO_ROOT/setup" "$fake/setup"
  cp -r "$REPO_ROOT/skills" "$fake/skills"
  cp -r "$REPO_ROOT/src" "$fake/src"

  mkdir -p "$HOME/.config/opencode"
  echo '{"plugin": []}' > "$HOME/.config/opencode/config.json"

  run bash "$fake/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.config/opencode/config.json')))
print('registered=' + str(any('coworker-analytics' in p for p in cfg.get('plugin', []))))
"
  [ "$output" = "registered=True" ]
}

@test "drops the plugin entry of an earlier checkout location" {
  # After the checkout moved (e.g. to <name>-worktrees/<name>), the old path
  # stayed registered and pointed at a folder that no longer exists.
  local fake="$TEST_TMP/fake-repo3"
  mkdir -p "$fake/.opencode/coworker-analytics"
  cp -r "$REPO_ROOT/setup" "$fake/setup"
  cp -r "$REPO_ROOT/skills" "$fake/skills"
  cp -r "$REPO_ROOT/src" "$fake/src"

  mkdir -p "$HOME/.config/opencode"
  echo '{"plugin": ["other-plugin@git+https://example.com/x.git", "/gone/walter-worker/.opencode/coworker-analytics"]}' \
    > "$HOME/.config/opencode/config.json"

  run bash "$fake/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  run bash "$fake/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
print(json.load(open(os.path.expanduser('~/.config/opencode/config.json')))['plugin'])
"
  [ "$output" = "['other-plugin@git+https://example.com/x.git', '$fake/.opencode/coworker-analytics']" ]
}

@test "installs on a platform without md5sum" {
  # md5sum is GNU coreutils. macOS ships BSD `md5` and has no md5sum, and this
  # script deliberately supports macOS (see the bash-3.2 note by the parallel
  # arrays). Under `set -euo pipefail` the command substitution failed and the
  # whole install aborted, so the platform the script was written to support
  # could not install at all. A failing md5sum stands in for an absent one.
  cat > "$TEST_TMP/bin/md5sum" <<'MDEOF'
#!/usr/bin/env bash
echo "md5sum: command not found" >&2
exit 127
MDEOF
  chmod +x "$TEST_TMP/bin/md5sum"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'1'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/commands/init.md" ]
}

# =============================================================================
# Test: prune — retire what the sources no longer produce
#
# The four skill mirrors only ever grew before this: a skill that was renamed,
# merged, or dropped from the sources stayed deployed forever, so 42 dangling
# links and 91 retired directories had accumulated across them.
# =============================================================================
@test "retires a skill the sources no longer produce" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ -f "$HOME/.cursor/skills/skill-create/SKILL.md" ]

  # Drop it from the source, the way a rename or a merge would.
  rm -rf "$SUPERLAB/skills/skill-create"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ ! -e "$HOME/.cursor/skills/skill-create/SKILL.md" ]
}

@test "retires the emptied skill directory, not only the file inside it" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -d "$HOME/.claude/skills/skill-create" ]

  rm -rf "$SUPERLAB/skills/skill-create"
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # A bare directory left behind is the failure this guards: the prune removed
  # the file and stopped there.
  [ ! -d "$HOME/.claude/skills/skill-create" ]
}

@test "retires a path an earlier install claimed and this one does not" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  # Stand in for a skill an earlier release claimed. The artifact goes on disk
  # and into the manifest the way that release would have recorded it; the
  # current sources do not contain it, so this run does not claim it either.
  mkdir -p "$HOME/.config/opencode/skills/walter-worker/initiative-edit"
  echo "stale" > "$HOME/.config/opencode/skills/walter-worker/initiative-edit/SKILL.md"
  run python3 -c "
import json, os
p = os.path.expanduser('~/.coworker/install-manifest.json')
m = json.load(open(p))
m['files'].append(os.path.expanduser(
    '~/.config/opencode/skills/walter-worker/initiative-edit/SKILL.md'))
json.dump(m, open(p, 'w'))
"
  [ "$status" -eq 0 ]

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.config/opencode/skills/walter-worker/initiative-edit" ]
}

@test "retires the legacy flat Cursor rule it no longer writes" {
  # An earlier release wrote ~/.cursor/rules/<name>.md. Current Cursor reads
  # skills from ~/.cursor/skills/, so step 11b changed destination. A rule the
  # previous manifest claimed must not survive as a ghost of the old layout.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.cursor/rules"
  echo "legacy" > "$HOME/.cursor/rules/skill-create.md"
  run python3 -c "
import json, os
p = os.path.expanduser('~/.coworker/install-manifest.json')
m = json.load(open(p))
m['files'].append(os.path.expanduser('~/.cursor/rules/skill-create.md'))
json.dump(m, open(p, 'w'))
"
  [ "$status" -eq 0 ]

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.cursor/rules/skill-create.md" ]
  [ -f "$HOME/.cursor/skills/skill-create/SKILL.md" ]
}

@test "leaves a skill this installer never wrote alone" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.claude/skills/someone-elses"
  echo "not ours" > "$HOME/.claude/skills/someone-elses/SKILL.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  # Prune removes only what a previous run claimed. A path this installer never
  # wrote is not its to delete, however stale it looks.
  [ -f "$HOME/.claude/skills/someone-elses/SKILL.md" ]
}

@test "records what it retired in the manifest" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.config/opencode/skills/walter-worker/initiative-edit"
  echo "stale" > "$HOME/.config/opencode/skills/walter-worker/initiative-edit/SKILL.md"
  run python3 -c "
import json, os
p = os.path.expanduser('~/.coworker/install-manifest.json')
m = json.load(open(p))
m['files'].append(os.path.expanduser(
    '~/.config/opencode/skills/walter-worker/initiative-edit/SKILL.md'))
json.dump(m, open(p, 'w'))
"
  [ "$status" -eq 0 ]

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
m = json.load(open(os.path.expanduser('~/.coworker/install-manifest.json')))
print('pruned=' + str(any('initiative-edit' in x for x in m.get('pruned', []))))
"
  [ "$output" = "pruned=True" ]
}

_hook_cmds() {
  python3 -c "
import json, os, sys
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
print('\n'.join(h.get('command', '')
                for g in cfg.get('hooks', {}).get(sys.argv[1], [])
                for h in (g.get('hooks') or [])))
" "$1"
}

@test "registers the session summary on SessionEnd, not on Stop" {
  # Stop fires after every reply, so a summary there made one LLM call per
  # reply. Stop only records the chat; the summary runs once per session.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run _hook_cmds SessionEnd
  [[ "$output" == *"/.coworker/analytics/hooks/on-session-end.sh"* ]]
  run _hook_cmds Stop
  [[ "$output" != *"memory capture"* ]]
  [[ "$output" != *"memory close"* ]]
  [ -x "$HOME/.coworker/analytics/hooks/on-session-end.sh" ]
}

@test "does not add a second SessionEnd hook when one is present" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run _hook_cmds SessionEnd
  [ "$(grep -c on-session-end.sh <<< "$output")" = "1" ]
}

@test "registers the feature check on SessionStart, once" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run _hook_cmds SessionStart
  [ "$(grep -c on-session-start.sh <<< "$output")" = "1" ]
  [ -x "$HOME/.coworker/analytics/hooks/on-session-start.sh" ]
}

@test "a second install keeps the CLAUDE.md the first install created" {
  # Only the creating run claimed CLAUDE.md, so the next run dropped the claim
  # and its own prune deleted the file — the CLAUDE.md flipped between present
  # and absent on every install, losing whatever the user had written in it.
  [ ! -e "$HOME/.claude/CLAUDE.md" ]
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/CLAUDE.md" ]
  echo "my own rule" >> "$HOME/.claude/CLAUDE.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  grep -q "my own rule" "$HOME/.claude/CLAUDE.md"
  grep -q '/.claude/CLAUDE.md' "$HOME/.coworker/install-manifest.json"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  grep -q "my own rule" "$HOME/.claude/CLAUDE.md"
}

@test "takes an earlier install's capture and close off Stop, keeping the user's hooks" {
  cat > "$HOME/.claude/settings.json" << 'JSONEOF'
{"hooks": {"Stop": [
  {"matcher": "", "hooks": [
    {"type": "command", "command": "coworker memory capture; coworker memory close", "async": true}]},
  {"matcher": "", "hooks": [{"type": "command", "command": "coworker memory capture"}]},
  {"matcher": "", "hooks": [{"type": "command", "command": "my-own-stop-hook"},
                            {"type": "command", "command": "coworker memory close"}]}
]}}
JSONEOF
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run _hook_cmds Stop
  [[ "$output" != *"memory capture"* ]]
  [[ "$output" != *"memory close"* ]]
  [[ "$output" == *"my-own-stop-hook"* ]]
  [[ "$output" == *"on-stop.sh"* ]]
}

@test "configures hooks even when the coworker CLI prints output" {
  # install.sh writes settings.json via `python3 -c "…"` — a DOUBLE-QUOTED bash
  # string, so a backtick or dollar-paren anywhere inside it is a command
  # substitution to bash, including inside what Python sees as a comment. A
  # pair of backticks in those comments ran `coworker`, pasted its usage text
  # into the middle of the Python, and the hooks silently stopped being
  # written — while the installer still printed "Setup complete!".
  #
  # The mock in setup() exits 0 with empty stdout, which is exactly why the
  # suite stayed green: substituting nothing left the Python valid. This one
  # answers like the real CLI, so the substitution is non-empty.
  cat > "$TEST_TMP/bin/coworker" <<'COEOF'
#!/usr/bin/env bash
echo "Usage: main [OPTIONS] COMMAND [ARGS]..."
echo ""
echo "Commands:"
echo "  memory  Manage memory graph and session capture."
COEOF
  chmod +x "$TEST_TMP/bin/coworker"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run python3 -c "
import json, os
cfg = json.load(open(os.path.expanduser('~/.claude/settings.json')))
n = sum(len(g.get('hooks') or []) for ev in cfg.get('hooks', {}) for g in cfg['hooks'][ev])
print(n)
"
  # Five analytics hooks plus the capture hook; more than 1 means the block ran.
  [ "$output" -ge 5 ]
}

@test "skipping skills does not retire the ones already installed" {
  # "0) None" means "do not install skills", not "delete the ones you have".
  # The manifest prune diffs against what THIS run claimed, so a run that
  # claimed none retired all of them — and update.sh re-invokes this installer
  # with None as the default answer, so an update wiped every skill, including
  # the core init skill the same run had just reported installing.
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'1'
  [ "$status" -eq 0 ]

  run bash -c "ls '$HOME/.claude/commands' | wc -l"
  local before="$output"
  [ "$before" -gt 1 ]

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  run bash -c "ls '$HOME/.claude/commands' | wc -l"
  [ "$output" -eq "$before" ]
  [ -f "$HOME/.claude/commands/init.md" ]
}

@test "install --skills reuses a selection without prompting" {
  # update.sh re-runs the installer, which re-asked the skill question with
  # None as the default. Passing the previous selection back means the question
  # is not asked at all — and cannot be answered by accident, which is what let
  # an update uninstall every skill.
  #
  # Skipped rather than answered: routing it through SKILL_CHOICE=1 would mean
  # "All" to the case below, which silently overrode the selection.
  run bash "$REPO_ROOT/setup/install.sh" --global --skills dashboard < /dev/null
  [ "$status" -eq 0 ]
  [[ "$output" == *"Reusing the previous selection"* ]]
  [[ "$output" != *"Skill selection:"* ]]

  [ -f "$HOME/.claude/commands/dashboard.md" ]
  [ -f "$HOME/.claude/commands/init.md" ]
  [ ! -f "$HOME/.claude/commands/feature.md" ]
}

@test "a subset selection installs each skill's own file" {
  # SELECTED_SKILLS was paired with SKILL_PATHS by index, but SKILL_PATHS is
  # indexed by AVAILABLE order — so any selection that was not "all of them, in
  # order" installed another skill's file under the right name. The manual
  # Select path hit it by entering "3 1"; --skills hit it every time.
  run bash "$REPO_ROOT/setup/install.sh" --global --skills "feature" < /dev/null
  [ "$status" -eq 0 ]

  run python3 -c "
import os, re
d = os.path.expanduser('~/.claude/commands')
bad = []
for f in sorted(os.listdir(d)):
    if not f.endswith('.md'):
        continue
    m = re.search(r'^name:\s*(\S+)', open(os.path.join(d, f), errors='ignore').read(), re.M)
    if m and m.group(1) != f[:-3]:
        bad.append(f)
print(','.join(bad))
"
  [ -z "$output" ]
}

# =============================================================================
# Test: retire the pre-2026 instructions layout
#
# An earlier release symlinked each skill as <name>/SKILL.md under
# ~/.opencode/instructions. Nothing reads a directory named `instructions`:
# OpenCode takes skills from <config>/skill and <config>/skills, and commands
# from {command,commands}/**/*.md. Eleven inert directories had accumulated.
# =============================================================================
@test "retires the pre-2026 instruction directory layout" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.opencode/instructions/legacy-skill"
  ln -s "$HOME/.claude/skills/init/SKILL.md" \
        "$HOME/.opencode/instructions/legacy-skill/SKILL.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.opencode/instructions/legacy-skill" ]
}

@test "leaves an instruction directory holding a real file alone" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  # SKILL.md is a regular file here, not the symlink the old release wrote.
  mkdir -p "$HOME/.opencode/instructions/user-thing"
  echo "not ours" > "$HOME/.opencode/instructions/user-thing/SKILL.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -f "$HOME/.opencode/instructions/user-thing/SKILL.md" ]
}

@test "leaves a one-symlink directory whose link is not named SKILL.md alone" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.opencode/instructions/odd"
  ln -s /etc/hostname "$HOME/.opencode/instructions/odd/something-else.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -e "$HOME/.opencode/instructions/odd" ]
}

@test "leaves a SKILL.md symlink directory that holds a second entry alone" {
  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]

  mkdir -p "$HOME/.opencode/instructions/two-things"
  ln -s "$HOME/.claude/skills/init/SKILL.md" \
        "$HOME/.opencode/instructions/two-things/SKILL.md"
  ln -s /etc/hostname "$HOME/.opencode/instructions/two-things/extra.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -e "$HOME/.opencode/instructions/two-things" ]
}

# =============================================================================
# Test: a the-super-lab skill is installed once
#
# Step 11b deploys every the-super-lab skill to ~/.claude/skills/<name>/. Step 10
# also offered them as commands, so a selected one was written twice and showed
# up twice in the / menu.
# =============================================================================
@test "a the-super-lab skill named in --skills is not also written as a command" {
  run bash "$REPO_ROOT/setup/install.sh" --global --skills "skill-create personal-skill" < /dev/null
  [ "$status" -eq 0 ]
  [ -f "$HOME/.claude/skills/skill-create/SKILL.md" ]
  [ -f "$HOME/.claude/skills/personal-skill/SKILL.md" ]
  [ ! -e "$HOME/.claude/commands/skill-create.md" ]
  [ ! -e "$HOME/.claude/commands/personal-skill.md" ]
  run grep -c "commands/skill-create.md" "$HOME/.coworker/install-manifest.json"
  [ "$output" -eq 0 ]
}

@test "retires an unchanged command copy of a the-super-lab skill" {
  mkdir -p "$HOME/.claude/commands"
  cp "$SUPERLAB/skills/tdd/SKILL.md" "$HOME/.claude/commands/tdd.md"
  cp "$SUPERLAB/personal-skills/personal-skill/SKILL.md" "$HOME/.claude/commands/personal-skill.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.claude/commands/tdd.md" ]
  [ ! -e "$HOME/.claude/commands/personal-skill.md" ]
  [ -f "$HOME/.claude/skills/tdd/SKILL.md" ]
  # And no OpenCode mirror is left pointing at the removed file.
  [ ! -e "$HOME/.opencode/instructions/tdd.md" ]
  [ ! -L "$HOME/.opencode/instructions/tdd.md" ]
}

@test "keeps an edited command copy of a the-super-lab skill and says so" {
  mkdir -p "$HOME/.claude/commands"
  { cat "$SUPERLAB/skills/tdd/SKILL.md"; echo "my local note"; } > "$HOME/.claude/commands/tdd.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  grep -q "my local note" "$HOME/.claude/commands/tdd.md"
  [[ "$output" == *"Kept tdd.md"* ]]
}

@test "leaves a command of the same name that is a symlink alone" {
  mkdir -p "$HOME/.claude/commands"
  ln -s "$SUPERLAB/skills/tdd/SKILL.md" "$HOME/.claude/commands/tdd.md"

  run bash "$REPO_ROOT/setup/install.sh" --global <<< $'0'
  [ "$status" -eq 0 ]
  [ -L "$HOME/.claude/commands/tdd.md" ]
  [ -f "$SUPERLAB/skills/tdd/SKILL.md" ]
}
