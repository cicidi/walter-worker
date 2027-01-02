---
name: walter-worker-fix
compatibility: claude-code,opencode
version: 0.2.6
description: Fix the walter-worker project itself, then distribute via upgrade. Use when user asks to fix an issue and it's
  in walter-worker source code (not just usage/config).
triggers:
- coworker-fix
- fix-coworker
when-to-use: Fix the walter-worker project itself, then distribute via upgrade. Use when user asks to fix an issue and it's
  in walter-worker source code (not just usage/config).
aliases:
- coworker-fix
- fix-coworker
---

# walter-worker-fix

Fix issues in the walter-worker project source code, run tests, open a pull request, then distribute the fix once it is on `master`.

## Workflow

### 1. Analyze

Determine if the issue is in walter-worker source code — not just a usage or config problem.

Indicators:
- Bug in `hooks/`, `setup/`, `src/ww/`, templates (`src/ww/templates/`), or skills (`skills/`)
- Behavior that affects ALL projects (global config, hooks, CLAUDE.md generation)
- Skill produces wrong output due to bad instructions
- Config/settings are corrupted because walter-worker wrote wrong values

If the issue is NOT in walter-worker code, report it as a separate issue and stop here.

### 2. Fix

Include the issue number in `{short-desc}`, for example `360-worktree`.
Other sessions share the main checkout, so work in a worktree of your own and
stage files by path. The default branch is `master`; nothing is pushed to it
directly (CLAUDE.md, Mandatory Guardrails).

```bash
# The main checkout: the folder the package is installed from. It can be
# ~/project/walter-worker or ~/project/walter-worker-worktrees/walter-worker.
# A checkout not pulled since the rename has the package under its older name, coworker.
WW=$(python3 -c 'from importlib.util import find_spec as f; from pathlib import Path; print(Path((f("ww") or f("coworker")).origin).resolve().parents[2])') || exit 1
[[ -n "$WW" && -d "$WW" ]] || exit 1
cd "$WW" || exit 1
git fetch origin || exit 1
repair="${WW%-worktrees/*}-worktrees/{short-desc}"
git worktree add -b fix/{short-desc} "$repair" origin/master || exit 1
cd "$repair" || exit 1
# Keep the installed checkout's path private to this worktree.
gitdir=$(git rev-parse --absolute-git-dir) || exit 1
printf '%s\n' "$WW" > "$gitdir/ww-main" || exit 1
# A checkout with no feature refuses edits. `ww feature list` shows the names.
ww feature activate {feature} -p "$PWD" || exit 1
pwd
```

Use the repair directory for all edits, tests and Git commands below. If the
shell starts afresh, set its working directory to the printed path from
`pwd` in the repair shell before continuing.

Edit the walter-worker source files. Follow project conventions:
- Match existing code style
- Update design docs and blueprint alongside code changes
- No speculative changes, no unrelated refactoring

### 3. Verify

Run tests and ensure nothing breaks:
```bash
python -m pytest tests/ -x -q
```

When `hooks/`, `setup/` or a hook script changed, also run the shell tests:
```bash
bats tests/setup/ tests/hooks/
```

### 4. Commit and open a pull request

From the repair directory, stage each changed path explicitly.

```bash
git add {each changed path}
git diff --cached --stat
git commit -m "fix: {desc}"
git push -u origin fix/{short-desc}
gh pr create --base master
gh pr checks --watch
```

The PR mode decides whether `gh pr create` and `gh pr merge` stop for the user
(the `pr-mode` skill). In `ask`, the call itself asks: do not work around it, and
when the user says no, report the link and stop here. In `auto`, go on, and say in
the reply which pull request was opened or merged. Never switch the mode yourself.

### 5. Distribute

After the pull request is merged, run this check from the repair directory
even in the original shell. Recover the checkout saved in step 2. Stop if
the path is missing, names the repair directory or belongs to another repo.

```bash
gitdir=$(git rev-parse --absolute-git-dir) || exit 1
IFS= read -r WW < "$gitdir/ww-main" || exit 1
[[ "$WW" = /* && -d "$WW" && ! "$WW" -ef . ]] || exit 1
root=$(git -C "$WW" rev-parse --show-toplevel) || exit 1
[[ "$root" -ef "$WW" ]] || exit 1
common=$(git rev-parse --path-format=absolute --git-common-dir) || exit 1
target=$(git -C "$WW" rev-parse --path-format=absolute --git-common-dir) || exit 1
[[ "$common" -ef "$target" ]] || exit 1
```

- A change under `src/` only: `git -C "$WW" pull --ff-only origin master`.
  The program `ww` is an editable install of that checkout, so this is enough.
- A change under `setup/`, `skills/`, `hooks/` or `src/ww/templates/`: update the
  plugin (`claude plugin update walter-worker@walter-worker`, or nothing with automatic
  updates on); the next fresh session rebuilds `ww` and restarts the dashboard.

Then run the real command that was broken and confirm it now works.

## Rules

- Only fix walter-worker code — don't fix symptoms in individual project configs
- Always run tests before committing
- The fix must be on `master` before upgrading (upgrade pulls from the remote)
- If tests fail, loop: fix → verify → retry until all pass
- Keep commits focused on one fix at a time
