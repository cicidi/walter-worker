---
name: walter-worker-fix
compatibility: claude-code,opencode
version: 0.2.0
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
- Bug in `setup/install.sh`, `src/coworker/`, templates (`src/coworker/templates/`), or skills (`skills/`)
- Behavior that affects ALL projects (global config, hooks, CLAUDE.md generation)
- Skill produces wrong output due to bad instructions
- Config/settings are corrupted because walter-worker wrote wrong values

If the issue is NOT in walter-worker code, report it as a separate issue and stop here.

### 2. Fix

Edit the walter-worker source files. Follow project conventions:
- Match existing code style
- Update design docs and blueprint alongside code changes
- No speculative changes, no unrelated refactoring

### 3. Verify

Run tests and ensure nothing breaks:
```bash
python -m pytest tests/ -x -q
```

When `setup/install.sh` changed, also run its tests (the installer has no dry-run flag):
```bash
bats tests/setup/
```

### 4. Commit and open a pull request

Other sessions share the main checkout, so work in a worktree of your own and
stage files by path. The default branch is `master`; nothing is pushed to it
directly (CLAUDE.md, Mandatory Guardrails).

```bash
# The main checkout: the folder the coworker package is installed from. It can be
# ~/project/walter-worker or ~/project/walter-worker-worktrees/walter-worker.
WW=$(python3 -c 'import coworker, pathlib; print(pathlib.Path(coworker.__file__).resolve().parents[2])')
cd "$WW" && git fetch origin
git worktree add -b fix/{short-desc} "${WW%-worktrees/*}-worktrees/{short-desc}" origin/master
# A checkout with no feature refuses edits. `coworker feature list` shows the names.
coworker feature activate {feature} -p "${WW%-worktrees/*}-worktrees/{short-desc}"
# ... edit, test ...
git add {each changed path}
git diff --cached --stat
git commit -m "fix: {desc}"
git push -u origin fix/{short-desc}
gh pr create --base master
gh pr checks --watch
```

Merge the pull request only when the user has said that agents may merge in
this repo. Otherwise report its link and stop here.

### 5. Distribute

After the pull request is merged:

- A change under `src/` only: `git -C "$WW" pull --ff-only origin master` (`$WW` as set in step 4).
  The `coworker` command is an editable install of that checkout, so this is enough.
- A change under `setup/`, `skills/`, `hooks/` or `src/coworker/templates/`: update the
  plugin (`claude plugin update walter-worker@walter-worker`, or nothing with automatic
  updates on); the next fresh session rebuilds `coworker` and restarts the dashboard.

Then run the real command that was broken and confirm it now works.

## Rules

- Only fix walter-worker code — don't fix symptoms in individual project configs
- Always run tests before committing
- The fix must be on `master` before upgrading (upgrade pulls from the remote)
- If tests fail, loop: fix → verify → retry until all pass
- Keep commits focused on one fix at a time
