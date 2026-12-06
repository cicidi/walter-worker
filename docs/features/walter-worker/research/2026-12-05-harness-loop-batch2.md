# Research: harness loop, batch 2 (three small fixes)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## Fix 1 — dashboard tests read the developer's password

**Now.** `src/coworker/dashboard/app.py:87` reads `COWORKER_DASHBOARD_PASSWORD` from the
environment on each request. `tests/python/test_dashboard_auth.py` sets or deletes the
variable itself. No other dashboard test does.

**Evidence.** On this machine the variable is set in the shell. Whole suite at `c2dad71`:
49 failed (24 in `tests/python/test_dashboard.py`, 16 in `test_dashboard_v2.py`, 8 in
`test_rules.py`, 1 in `tests/analytics/test_e2e_setup.py`), every one with HTTP 401. With
`env -u COWORKER_DASHBOARD_PASSWORD`: 1234 passed. CI does not set the variable, so CI is green.

**Proposed.** One autouse fixture in `tests/conftest.py`, next to `_no_real_project_catalog`:
delete `COWORKER_DASHBOARD_PASSWORD` and `COWORKER_DASHBOARD_USER` before each test. A test
that needs them sets them afterwards with `monkeypatch.setenv`, as `test_dashboard_auth.py`
already does.

**Risk.** `tests/analytics/test_e2e_setup.py` may start the dashboard in a subprocess; a
fixture's `monkeypatch.delenv` reaches a subprocess only if the test passes `os.environ` on.
To check.

## Fix 2 — the `walter-worker-fix` skill tells the agent to break the project's rules

**Now.** `skills/walter-worker-fix/SKILL.md` (version 0.1.0), step 4:
`git add -A`, `git commit`, `git push origin main`.

**Conflicts.**
- `CLAUDE.md`, Mandatory Guardrails: "Never push to main/master — all changes through PR".
- Standing rule in `~/.coworker/rules.yaml`: "Stage files by explicit path. Never use
  `git add -A`": the working tree may hold another session's uncommitted work.
- The default branch is `master`; `main` does not exist on the remote.
- Step 3 runs `bash setup/install.sh --dry-run`. UNKNOWN whether the installer has that flag;
  to check before keeping the line.
- Step 5 says the upgrade skill is needed to distribute. For a change under `src/` the CLI is
  an editable install of the main checkout, so `git pull --ff-only` there is enough; the
  installer is needed only when `setup/`, `skills/` or templates change.

**Proposed.** Rewrite steps 3-5: work in a worktree under `~/project/walter-worker-worktrees/`
from `origin/master`; run the suite with `env -u COWORKER_DASHBOARD_PASSWORD` until Fix 1 is
in; stage by path; push the branch; open a PR; wait for CI. Whether the agent then merges the
PR itself is the user's decision and is asked separately; until answered the skill says
"report the PR link". Bump `version` to 0.2.0 (the pre-commit hook requires a bump).

## Fix 3 — old backup files in the root of `~/.claude/`

**Now.** 27 files and one folder that nothing reads (sources: `ls ~/.claude`; `grep` for the
names in `~/.claude/settings.json` hook commands, `~/.coworker/scripts`, the `ccr` shell
functions):
- 14 `settings.json.bak*` files, 2026-06-10 to 2026-12-05;
- 9 `settings.json.ccr-backup-*` and 1 `settings-ccr.json.ccr-backup-*`, written by the
  claude-code-router tool each time it changed the file;
- `commands-stale-backup-20261124/` (44 KB), `CLAUDE.md.bak-20261205`;
- `hooks/on-self-heal.sh` (2026-06-23); no hook entry in any settings file names it.

They are copies of settings files, so they can hold tokens from the `env` block.

**Proposed.** Move, not delete, into `~/.claude/backups/archive-20261205/`, keeping names.
Leave in place: `settings.json`, `settings.local.json`, `settings-ccr.json` (used by the
`claude-ccr` shell function), both `*.ccr-original` files (inference: the router may restore
from them), and the three backups made today by `/doctor` and this loop (their undo commands
were given to the user with these paths).

**Risk.** A tool that looks for a backup by its old path. None found by `grep`; the router's
own code was not searched (`~/.claude-code-router` holds a database, not sources).

## Not in this batch

`tests/python/test_skill_factory_integration.py::TestSuperLabSource::test_walter_worker_skills_have_skill_md`
fails because `~/project/the-super-lab/skills/spec-html-standard/` holds two standard files and
no `SKILL.md`. Which side is wrong (the test, or the folder's place under `skills/`) is not
decided.

## Fix 4 — a retired Stop hook is still installed in one project

**Now.** `~/project/the-super-lab/.claude/settings.json` (not tracked by git) holds a Stop hook
`coworker state-update`. `src/coworker/adapters/claude.py:276-295` says why the hook was
retired ("Called without --summary it only ever appended an empty 'Progress checkpoint'
line, every turn") and removes it on sync, but only from the settings file that sync is
pointed at; a global sync never visits this project file.

**Evidence.** `docs/state/state-2026-12-05.md` in that project holds only empty
"_Progress checkpoint._" entries; the project has 14 such files. `/doctor` on 2026-12-05
measured one run of this hook at 30,476 ms out of 196. Nothing reads `state-<date>.md`:
`on-session-start.sh` reads `docs/state/todo.md` and the wayfinder map.

**Proposed.** Back up the file, then remove that one hook entry (leaving `permissions` as
it is). The 14 state files stay. Two other catalog projects carry the same hook in a
tracked file (`hackathon-video-gen`, `jac-hack`); not touched in this batch.

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch2-advocate.md`. A first reviewer stalled for
45 minutes and was stopped; the second pass was time-boxed. What changed in the plan:

- Fix 1: the fixture uses `raising=False` (the variable is unset in CI). Verified: with the
  variable set, the whole suite went from 49 failed to 1234 passed.
- Fix 2: the installer has no `--dry-run`; the line now points at `bats tests/setup/`. The
  opening line and the Rules line are rewritten too, and section 9 of the global CLAUDE.md
  template says "open a pull request". The `env -u` workaround is left out because Fix 1
  ships in the same pull request. The version is bumped by hand: `core.hooksPath` is not
  set in this clone, so `.githooks/pre-commit` does not run.
- Fix 3 (done on this machine, not in this repo): the list was built from a fresh `ls`; 19
  items moved to `~/.claude/backups/archive-20261205/`, folder mode 700, files 600. Left in
  place: `settings.json.bak` and `CLAUDE.md.bak-20261205` (recent, maker unknown),
  `statusline-command.sh.bak`, the newest router backup of each file, both `*.ccr-original`.
- Fix 4 (done on this machine): the hook entry is removed from
  `~/project/the-super-lab/.claude/settings.json`; `permissions` is unchanged.

Follow-ups, not done: `src/coworker/templates/local_claude_md.py:30` still points at
`docs/state/state-{taskname}.md`; `hackathon-video-gen` and `jac-hack` carry the retired
hook in a tracked file; `core.hooksPath` is unset in the main clone.
