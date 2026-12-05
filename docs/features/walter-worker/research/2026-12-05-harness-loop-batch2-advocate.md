# Advocate report: harness loop, batch 2

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch2.md`. Time-boxed pass: 12 read-only
commands, no pytest run. "Not checked" means exactly that.

## Fix 1 — autouse fixture that unsets the dashboard password: AMENDED (safe to do)

Evidence
- `tests/conftest.py` and `tests/python/conftest.py` are the only conftest files; there is no
  `pytest.ini`, and `pyproject.toml:43` sets markers only. So `tests/conftest.py` covers
  `tests/analytics`, `tests/python`, `tests/hooks`, `tests/memory`, `tests/setup`.
- `src/coworker/dashboard/app.py:87` and `:93` read both variables inside `__call__`, per request.
- `tests/analytics/test_e2e_setup.py:65-66` uses `TestClient(app)` in the same process. The file
  has no `subprocess` call. The research's subprocess risk does not apply.
- No `scope=` fixture and no module-level `TestClient` in `test_dashboard.py`, `test_dashboard_v2.py`,
  `test_rules.py`, so a function-scoped fixture runs before every request.
- `test_dashboard_auth.py:30-144` and `test_cli.py:2500` use `monkeypatch.setenv` inside the test,
  which runs after an autouse fixture; they keep working.

Change
- Write `monkeypatch.delenv(NAME, raising=False)`. Without `raising=False` the fixture raises
  `KeyError` wherever the variable is not set, which is CI (`.github/workflows/ci.yml:17`).
- Not checked: the 49 failed / 1234 passed numbers (pytest was not run in this pass).

## Fix 2 — `walter-worker-fix` skill: CONFIRMED, with five amendments

Evidence
- `skills/walter-worker-fix/SKILL.md:57` `git add -A`, `:60` `git push origin main`.
  `CLAUDE.md:15` "Never push to main/master". `git branch -r` shows `origin/master`, no `origin/main`.
- `setup/install.sh:48-56` accepts `--global`, `--project`, `--skills`, `--help`; anything else
  prints "Unknown argument" and exits 1. `--dry-run` is not a flag; the `|| true` hides the error,
  so the line checks nothing.
- No other `skills/*/SKILL.md` has `git add -A` or a push to main/master. `--force` appears in
  `feature/SKILL.md:85` and `walter-worker-upgrade/SKILL.md:143,200`, each time behind the user's word.
- `walter-worker-upgrade/SKILL.md:35` confirms the editable install: "a `git pull` is the upgrade".

Change
1. Drop the `--dry-run` line, or replace it with `bash -n setup/install.sh` (syntax check only).
2. Rewrite line 19 and the Rules line 71 ("Always push before upgrading") too, not only steps 3-5.
3. `src/coworker/templates/global_claude_md.py:82` repeats "commit, push, then invoke
   walter-worker-upgrade". Change it in the same PR or list it as a follow-up, or the global
   CLAUDE.md and the skill disagree.
4. Do not write the `env -u COWORKER_DASHBOARD_PASSWORD` workaround into the skill if Fix 1 ships
   in the same batch.
5. The pre-commit hook is not active here: `core.hooksPath` is unset and `.git/hooks` holds no
   hook. Bump to 0.2.0 by hand; nothing local will stop a missed bump. Not checked: whether CI checks it.

## Fix 3 — move old backups out of the `~/.claude/` root: AMENDED

Evidence
- None of the names appears in `~/.zshrc`, `~/.bashrc`, `~/.profile`, `~/.zshrc.secrets`,
  `~/.zshenv`, `~/.zprofile`, `~/.coworker/scripts`, `~/.coworker/analytics/hooks`, the two
  top-level `~/.claude-code-router/*.mjs` files, or any `~/project/*/.claude/settings*.json`.
  `on-self-heal` has 0 hits in the three user settings files and in `src/coworker` and `setup/`.
- `~/.claude/backups/` holds exactly five `.claude.json.backup.*` files (the rotation) and a
  foreign folder `commands-cleanup-20260925-085050` that has survived there since 2026-09-25.
  So Claude Code's rotation leaves other entries alone. The proposed target is safe;
  `~/.claude-archive/` is not needed.
- `~/.zshrc` defines `claude-ccr` and names `settings-ccr.json` only (3 and 2 hits), no backup name.

Change
1. The counts are off. `ls` shows 13 `settings.json.bak*` files, not 14; 25 files and 1 folder, not 27.
   Build the move list from a fresh `ls` and print it before moving.
2. `statusline-command.sh.bak` is in the root and not in the research. Decide: move or leave
   (no settings file names it).
3. `CLAUDE.md.bak-20261205` was made today and its maker is unknown (not coworker code). Leave it,
   like the three settings backups made today.
4. Leave the newest `ccr-backup` of each file (`settings.json…2026-11-24T07-49-52`,
   `settings-ccr.json…2026-11-24T07-50-54`). The router's own code was not searched, and it may
   restore from the latest one.
5. `settings.json.bak` is mode `rw-rw-r--` and the backups folder is `rwxrwxr-x`. After the move:
   `chmod 700` the archive folder and `chmod 600` the files in it. They can hold tokens.
- Not checked: the router's installed code, plugins, cron jobs.

## Fix 4 — remove the `coworker state-update` Stop hook from the-super-lab: CONFIRMED

Evidence
- The file has two top keys, `hooks` and `permissions`, and one hook in total: Stop, `coworker
  state-update`. It is not tracked by git.
- Only `src/coworker/cli.py:360` touches `state-<task>.md`, and it writes. No reader in
  `src/coworker`, `setup/`, `~/.coworker/scripts` or `~/.coworker/analytics/hooks`
  (`on-session-start.sh:70,96` reads the wayfinder map and `todo.md`).
- Nothing adds the hook back. `adapters/claude.py:276-295` removes it. `setup/install.sh:896`
  only lists it for the uninstall manifest; `install.sh:673` adds `on-stop.sh` only.
  `adapters/opencode.py:70` is an OpenCode permission, not a hook.
- 14 `state-*` files exist, as the research says. Not checked: the 30,476 ms timing.

Change
- Remove the whole group, as the adapter does, and do not leave `"Stop": []` with nothing in it
  unless that is how the adapter leaves it (it does; either form is valid).
- Use Edit, not Write, and put the backup in the Fix 3 archive folder, not beside the file.
- Follow-up, not blocking: `src/coworker/templates/local_claude_md.py:30` still points the agent at
  `docs/state/state-{taskname}.md`, which will no longer be updated.
- Sessions already open in that project may keep the old hook until they restart.
