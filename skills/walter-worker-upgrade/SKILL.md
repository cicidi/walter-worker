---
name: walter-worker-upgrade
version: 0.2.0
description: 'Use when updating the walter-worker installation — pulls the latest
  walter-worker, re-runs the installer with the saved choices, merges template
  updates into the global CLAUDE.md, restarts the dashboard and checks the result.'
triggers:
- update walter-worker
- update ai-worker
- update coworker
- upgrade coworker
- pull latest coworker
- refresh coworker
- sync coworker
when-to-use: 'When the user''s walter-worker installation is out of date and needs

  the latest code, skills, analytics hooks, MCP config, or CLAUDE.md

  rules synced to all IDEs.'
license: MIT
compatibility: claude-code,opencode
---

# walter-worker-upgrade

Brings this machine's walter-worker installation up to date: the code, the
skills, the hooks, the global CLAUDE.md and the dashboard. Two scripts and one
command do the work; this skill says in which order to run them, what to check
before, and what to check after.

## What comes from where

| Part | Source | Installed to | Installed by |
|------|--------|--------------|--------------|
| `coworker` code | `~/project/walter-worker/src` | nowhere — the package is an editable install that imports from this folder | a `git pull` is the upgrade |
| walter-worker's own skills (`skills/*`) | `~/project/walter-worker/skills/` | `~/.claude/skills/<name>` and `~/.config/opencode/skills/walter-worker/` | `coworker sync` (Claude) and installer step 6 (OpenCode) |
| the-super-lab skills (`skills/*`, `personal-skills/*`) | **the branch checked out** in `~/project/the-super-lab` | `~/.claude/skills/<name>` and `~/.cursor/skills/<name>` (copies), `~/.config/opencode/skills/the-super-lab[-personal]/<name>` (links) | installer step 11b |
| Hook scripts | `src/coworker/analytics/hooks/` | `~/.coworker/analytics/hooks/` (copies) and `~/.claude/settings.json` | installer step 14 |
| Global `~/.claude/CLAUDE.md` | `src/coworker/templates/global_claude_md.py` | merged into the existing file | `coworker upgrade` (the installer only creates the file when it is missing) |
| Dashboard on port 8099 | its own clone at `~/.coworker/deploy/walter-worker` | — | the service pulls the clone each time it starts |

Three facts that follow from this table and are easy to get wrong:

- A skill folder in `~/.claude/skills/` that is a link into `~/project/walter-worker/skills/`
  is the repo's working tree. `coworker sync` leaves such a folder alone.
- `~/.coworker/skills/` keeps a copy of each of walter-worker's own skills.
  `coworker sync` refreshes that copy from the repo before it installs it, so
  the copy is never the place to edit a skill.
- The installer deploys the-super-lab from whatever is checked out there, not
  from `origin/master`. A branch that is behind the remote default branch
  installs older skills.

## Process

### Phase 1: Look before changing anything

```bash
WW=~/project/walter-worker
SL="${THE_SUPER_LAB_DIR:-$HOME/project/the-super-lab}"

default_branch() {   # the remote's default branch: master here, main elsewhere
  git -C "$1" ls-remote --symref origin HEAD | awk '/^ref:/ {sub("refs/heads/","",$2); print $2}'
}

git -C "$WW" fetch origin --quiet
DEFAULT=$(default_branch "$WW")
echo "walter-worker: on $(git -C "$WW" rev-parse --abbrev-ref HEAD), default branch $DEFAULT"
git -C "$WW" status --short
git -C "$WW" log --oneline "HEAD..origin/$DEFAULT"

if [ -d "$SL/.git" ]; then
  git -C "$SL" fetch origin --quiet
  SL_DEFAULT=$(default_branch "$SL")
  echo "the-super-lab: on $(git -C "$SL" rev-parse --abbrev-ref HEAD), default branch $SL_DEFAULT"
  git -C "$SL" status --short
  git -C "$SL" log --oneline "HEAD..origin/$SL_DEFAULT"
fi
```

Stop and tell the user, instead of going on, when:

- walter-worker is not on its default branch, or has uncommitted changes to
  tracked files. `setup/update.sh` merges the remote default branch into
  whatever is checked out.
- the-super-lab is on another branch that lacks commits from its remote default
  branch (the last `git log` prints them). The installer would deploy the older
  skills. That checkout may belong to another session: report the missing
  commits and ask before merging or switching branches there.

### Phase 2: Back up

```bash
B=~/.coworker/backups/pre-upgrade-$(date +%Y%m%d-%H%M%S)
mkdir -p "$B"
cp ~/.claude/settings.json ~/.claude/CLAUDE.md ~/.coworker/coworker.yaml "$B"/ 2>/dev/null
cp -r ~/.coworker/analytics/hooks "$B"/hooks 2>/dev/null
( cd ~/.claude/skills && for d in */; do
    [ -L "${d%/}" ] && echo "LINK ${d%/} -> $(readlink "${d%/}")" || echo "$(md5sum "$d/SKILL.md" 2>/dev/null | cut -c1-8) ${d%/}"
  done ) > "$B/skills-before.txt"
echo "$B"
```

Tell the user the backup folder.

### Phase 3: Update the code and re-run the installer

```bash
cd ~/project/walter-worker && bash setup/update.sh < /dev/null
```

`update.sh` merges the remote default branch, then runs `install.sh` with the
install mode and the skill selection recorded by the last install. With no
input it answers its questions with the defaults: no extra command skills are
selected (the ones already installed are kept) and its own pull of
the-super-lab is skipped. The installer still tries a fast-forward pull of
the-super-lab (step 3) and then deploys the branch checked out there.

If the pull changed `pyproject.toml`, run `pip install -e ~/project/walter-worker`
so new dependencies and commands are installed.

The installer ends with `coworker sync`, which writes MCP servers, permissions
and walter-worker's own skills. Lines ending in `left alone` name skill folders
that are links into the repo; that is expected.

### Phase 4: Merge template updates into the global CLAUDE.md

```bash
coworker upgrade --dry-run
```

Read the plan. Every section is one of:

| Action | Meaning |
|--------|---------|
| `KEEP` | unchanged, or only the user edited it |
| `OVERWRITE` | the template changed and the user did not edit it — replaced |
| `MERGE_ADD` | a new template section — added |
| `OUTDATED` | no longer in the template — reported, never deleted |
| `CONFLICT` | both changed — the user's version is kept and the lines at stake are listed |

When the plan has only `KEEP`, there is nothing to do. Otherwise show the plan
to the user and run `coworker upgrade --yes`; it takes a backup first. Use
`--force` only when the user says so: it replaces the sections they edited.

Never write rules into CLAUDE.md by hand during an upgrade. The template is the
only source.

Project-level `CLAUDE.md` and `CLAUDE.local.md` are not part of an upgrade. The
standing-rules block in `CLAUDE.local.md` is rewritten by the Rules page of the
dashboard and by `coworker feature activate`.

### Phase 5: Restart the dashboard

```bash
systemctl --user is-enabled coworker-dashboard >/dev/null 2>&1 \
  && systemctl --user restart coworker-dashboard
```

The service fast-forwards its clone at `~/.coworker/deploy/walter-worker` when it
starts. Skip this phase when the unit does not exist.

### Phase 6: Verify

```bash
git -C ~/project/walter-worker log --oneline -1
git -C ~/project/walter-worker status --short      # must print nothing new
( cd ~/.claude/skills && for d in */; do
    [ -L "${d%/}" ] && echo "LINK ${d%/} -> $(readlink "${d%/}")" || echo "$(md5sum "$d/SKILL.md" 2>/dev/null | cut -c1-8) ${d%/}"
  done ) > "$B/skills-after.txt"
diff "$B/skills-before.txt" "$B/skills-after.txt"
diff -q ~/.claude/settings.json "$B/settings.json"
coworker upgrade --dry-run | tail -3
git -C ~/.coworker/deploy/walter-worker log --oneline -1 2>/dev/null
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8099/   # 200, or 401 when a password is set
```

Report to the user, with the command output as evidence:

- walter-worker: the commit before and after.
- Skills: which changed (the `diff` above), and that the repo is still clean.
  A changed file under `~/project/walter-worker/skills/` after an upgrade means
  something wrote through a link — stop and investigate.
- Global CLAUDE.md: what was merged, and any `CONFLICT` left for the user.
- the-super-lab: the branch that was deployed, and commits it lacks.
- Dashboard: the commit its clone is at and the HTTP status.
- The backup folder.

When nothing changed anywhere, say "already up to date" and show the evidence.

## Anti-patterns

### 1. Writing CLAUDE.md rules by hand

CLAUDE.md governs the agent's own behaviour. Every change in an upgrade comes
from `coworker upgrade`; a section the template does not have is not added.

### 2. Forcing over the user's edits

`CONFLICT` means the user changed a section the template also changed. Report
it and leave it. `--force` needs the user's word.

### 3. Editing the installed copy of a skill

A copy under `~/.claude/skills/` or `~/.coworker/skills/` is overwritten by the
next install or sync. Edit the skill in its repo and open a pull request.

### 4. Changing another session's checkout

the-super-lab's working tree is often on a feature branch with uncommitted
work. Report that it is behind; do not switch its branch, stash or reset there.

### 5. Reporting success without the diff

"Upgrade complete" is a claim. The before/after skill list, `git status` and
the HTTP status are the evidence.
