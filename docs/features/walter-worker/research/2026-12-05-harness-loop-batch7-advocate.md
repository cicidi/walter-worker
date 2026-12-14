# Advocate report: harness loop, batch 7

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch7.md`. Nothing was changed.
Checked against origin/master (78f0335) and, read-only, this machine (names and yes/no only).
The direction stands. Six things in how it is built need to change before coding.

## 1. Cron environment — AMENDED

- **PATH is `/usr/bin:/bin`.** `/etc/crontab:9` has its PATH line commented out; the user crontab has no PATH line.
- **`coworker` runs there.** `env -i HOME PATH=/usr/bin:/bin ~/.local/bin/coworker --help` exits 0 (shebang `/usr/bin/python3`, 3.12.7).
- **`systemctl --user` does not.** Bare env: `Failed to connect to bus: No medium found`, exit 1. With only `XDG_RUNTIME_DIR=/run/user/<uid>` added: `active`, exit 0 (linger is on). As proposed, the check would report "dashboard down" every 30 minutes: the same false alarm it is meant to end.
- **`ruff` is not found.** It lives in `~/.local/bin`; under cron PATH `command -v ruff` exits 127. `python3 -m ruff` works (0.15.21, the CI pin, `ci.yml:29`). The old scanner got `FileNotFoundError`, read empty output as 0 errors, and never linted from cron.
- **The unit has a drop-in.** `coworker-dashboard.service.d/public.conf` holds `ExecStart=` (reset) and a second `ExecStart`; comment lines also contain the text `ExecStart=`. `systemctl show` needs the bus.

Change: dashboard check is HTTP only (`/` answered 401 here: up). "Unit exists" = the file `~/.config/systemd/user/coworker-dashboard.service` exists. Port = last non-comment `ExecStart` across the unit file and its `.d/*.conf`, default 8099. Drop `is-active`. Run tools as `sys.executable -m ruff` and `-m pytest`.

## 2. Where the suite runs — AMENDED (use the deploy clone)

- **The CLI is an editable install of the main checkout** (`coworker.__file__` is `~/project/walter-worker/src/...`). So "the repository the package is installed from" is whatever branch a session left there. If that branch is older than this merge, cron gets `No such command check` and the result file silently goes stale.
- **A red result there is not trustworthy.** Today's cron log: `16:30 Tests: 1 failing`, 17:00 onward clean. The scanner keeps only the first 2000 characters, so the cause is lost (collision or work in progress: unknown).
- **What a run writes:** only ignored files (`.pytest_cache/`, `.ruff_cache/`, `.coverage`, `__pycache__/`); `git status --short` in the main checkout is empty after 35 runs.
- **Isolation is opt-in.** `tests/conftest.py:59-84` isolates the dashboard password and the project catalog for every test; `tests/python/conftest.py:12` (`temp_coworker_dir`) is not autouse; 5 test files name the real home (not read). pytest temp folders are numbered per run, so two runs do not share them.
- **The suite is fast under cron:** `1182 passed, 75 skipped, 2 xfailed in 35s` (scan log). The "4 to 6 minutes" comment in the old script is out of date.
- **Verified:** `PYTHONPATH=~/.coworker/deploy/walter-worker/src` beats the editable install (the dashboard drop-in uses the same trick). The clone is clean and at 78f0335.

Change: the cron lines set that `PYTHONPATH`; the command finds its repository from `coworker.__file__`. Then the command and the suite both come from deployed master. Do not `git pull` from cron (the running dashboard serves static files from that clone). Record repository, commit, and the passed/skipped/failed counts; a jump in "skipped" must be visible. Timeout 300 s.

Which answers "is my harness healthy" better: the quick checks do. The suite on master mostly repeats CI (`ci.yml:17,30,75`); its only extra is "passes with this machine's Python and packages". The deploy clone answers that cleanly. The main checkout answers "is someone's current branch green", which belongs to that session. bats is in `~/.npm-global/bin`, not on cron PATH: call the result "pytest", not "the whole suite".

## 3. The session-start sentence — AMENDED

- **`additionalContext` is read by the model, not the owner.** The goal "is seen" is only met if the agent repeats it. Hook output also has a top-level `systemMessage` field that is shown to the user. Not tested here: try it in one real session first.
- **All passed:** no words for the model. Show the owner the short line through `systemMessage` (zero context cost). If that field does not display at session start, fall back to the one short sentence.
- **A failure can mislead.** The hook already says "Start by telling the user where things stand". Global CLAUDE.md section 9 tells agents to fix walter-worker. An agent in an unrelated project would start repairing it.
- **"Two days" is too loose** for a 30-minute check. Quick result older than 2 hours: the cron job has stopped; say that and do not show the old verdict. Test result older than 36 hours: same.
- **Never copy raw pytest or ruff output into the context.** Counts and check names only, capped at 300 characters.
- **The reply is built by one Python process.** An uncaught error would lose the initiative message too. Wrap the new block in `try/except Exception`; a JSON file holding `[]` or `null` must not raise.

Exact wording (no single quote in any of them):
- Passed, to the owner only: `Harness check {time}: all passed.`
- Failed: `Harness check {time} failed: {names}. This concerns the walter-worker installation on this machine, not this project. Tell the user in one line. Do not investigate or fix it unless the user asks.`
- Tests failed adds: `pytest at commit {commit} of {repo}: {n} failed.`
- Stale: `The scheduled harness check has not run since {time}. Tell the user in one line that it may have stopped.`
- Unreadable: `The harness check result at {path} could not be read. Tell the user in one line.`

bats cases to add: no file; passed; failed; stale; malformed; valid JSON that is not an object.

## 4. The three quick checks — AMENDED

- **Session data, 24-hour rule: REFUTED.** `analytics.db`: 14 gaps longer than 24 hours in the last 90 days, the longest 375 hours. The claim "the next session start writes data" is wrong: only `on-stop.sh` calls the importer. So the first session after any day off opens with a false failure, every time. Replace it: fail when the newest transcript in `~/.claude/projects/*/*.jsonl` is more than 2 hours newer than the newest `messages.ts`. No sessions means no alarm. Cost: 80 files, under 10 ms. `ts` is UTC with a `Z`; compare in UTC.
- **Hooks: passes when there are none.** "Every listed hook exists" is true for an empty list, which is what a wiped `settings.json` looks like. Add: fail when `~/.coworker/install-manifest.json` exists and no hook into `analytics/hooks/` is listed. Today: 7 listed, 7 exist. A listed hook whose file is gone is a real fault, not a false alarm.
- **Dashboard:** truthful once point 1 is applied. No unit file: skipped, and the result says "skipped", not "ok".
- **Add one:** `~/.claude.json` parses and its `mcpServers` count has not dropped to zero since the last result (today's wipe; 3 servers now).
- **Optional second:** the installed `on-session-start.sh` equals the copy in the deploy clone (merged but never deployed; this batch needs exactly that step).
- **Do not add:** hidden skills (37 `skillOverrides` entries are deliberate) or memory recall (a usage number for the dashboard, not pass or fail).

## 5. Size — AMENDED (cut four things)

- No health or doctor command exists. `coworker status` shows config. The dashboard "Data health" page (`queries_v2.py:521`, `/api/v2/health`) is field coverage. No duplication; do not name the module "health".
- No design, PRD or decision under `docs/features/walter-worker/` mentions cron, a scanner or a check command (grep found only `health: active` front matter). Nothing to contradict.
- Cut: `systemctl is-active`. Cut: keeping the test result inside the quick file; write `harness-check.json` and `harness-tests.json` instead, which removes the read-then-rewrite. Cut: the second module; one `cli_check.py` with `register_check` (pattern: `cli.py:32-35`, `cli_autoworker.py:11`). Cut: bats from cron.
- Both cron lines fire at 06:00 and 18:00. Run the tests at minute 15.

## 6. The local cron change — CONFIRMED, with an order

- The crontab holds only the three job lines and two comment lines. No variables, no other jobs. No systemd timer does this work.
- private app: the script writes to its own `logs/loop_check/` (100 files, 68 MB). Removing the cron line stops the growth. Leave the script and the folder.
- No reader of the old scripts or logs in `src`, `setup`, `skills` or `tests` (grep empty). `install.sh` and `uninstall.sh` do not touch the crontab; `uninstall.sh` works from the manifest, so the new status files need no installer change. After an uninstall the cron lines stay: a manual step to note.
- Order: merge; upgrade (deploys the hook and restarts the dashboard, which pulls the clone); run each new line once by hand under `env -i HOME=$HOME PATH=/usr/bin:/bin`; only then back up and replace the crontab. Read the crontab again just before writing: another agent shares this machine.
- Keep the old logs next to the retired scripts; do not delete them. Print one line per run. No `%` in a cron line.

## Not verified

- That `systemMessage` is displayed at session start.
- Why the 16:30 run failed.
- What the 5 test files that name the real home do with it.
