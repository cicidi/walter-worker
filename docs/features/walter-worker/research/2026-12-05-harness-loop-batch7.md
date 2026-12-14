# Research: harness loop, batch 7 (one scheduled check that tells the truth and is seen)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## The owner's decision

Asked with options on 2026-12-05, the owner chose: stop the private app job; merge the other two
into one; fix the port; drop the checks that mean nothing now; run the whole suite twice a
day; show the last result at the start of every new session.

## What exists (this machine)

Three cron lines, each every 30 minutes:

- `~/project/<private app>/loop_check.sh` — `mvn test`; fails every run; last commit there 2026-08-06.
- `~/.coworker/scripts/30min-check.py` (2026-07-14) and `~/.coworker/scripts/code-scanner.py`
  (last edited 2026-09-25). Neither is in this repository; nothing in `src`, `setup` or
  `skills` refers to them.
- Both ask the dashboard on port 8080. It is a systemd unit on port 8099 and answers 401
  (a password is set). 3124 false "dashboard down" lines since 2026-07-16.
- The scanner runs the whole suite every 30 minutes in the main checkout (35 runs today)
  and runs `ruff check --fix` there when ruff finds something, which edits the working tree.
- Checks that mean nothing now: commands equal between `~/.claude/commands` and
  `~/.opencode/instructions`; at least 17 skill folders; `~/.coworker/status/claude/current.state`
  exists (last written 2026-09-24); a process named `auto_import` (data has come through
  hooks since then).
- Nobody reads the output: `/dev/null`, a 4.7 MB log, `/tmp/code-scanner-cron.log`,
  `latest-issues.txt`.

## Proposed

**A command in the package, so it is tested and needs no copied script.**

`coworker check [--tests]`, in a new `src/coworker/cli_check.py` with the logic in
`src/coworker/healthcheck.py`. Each check returns a name, ok or not, and one short sentence.

Quick checks (every run):
1. Dashboard: when the `coworker-dashboard` user unit exists, `systemctl --user is-active`
   says active and `http://127.0.0.1:<port>/` answers (200 or 401 both mean up). The port is
   read from the unit's `ExecStart` (`--port N`), default 8099. No unit: the check is skipped.
2. Hooks: every hook command in `~/.claude/settings.json` that points into
   `~/.coworker/analytics/hooks/` names a file that exists.
3. Session data: the newest row of `messages` in `analytics.db` is less than 24 hours old.
   (This is what the old "daemon" check was for.)

With `--tests` (twice a day):
4. `ruff check src tests` (no `--fix`) and the whole pytest suite, in the repository the
   package is installed from, with the branch and commit recorded. A timeout is a failure.

Result: `~/.coworker/status/harness-check.json`, written through a temp file: time, the list
of checks, and the last test run (kept when a quick run rewrites the file). Exit code 1
when anything failed.

**Shown at session start.** `on-session-start.sh` reads that file and adds one sentence:
"Harness check <time>: all passed." or "Harness check <time>: <the failed checks>." plus a
note when the result is more than two days old. No file: nothing is added.

**On this machine, after the merge (not in the repository):** back up the crontab; replace
the three lines by two (`*/30 … coworker check`, `0 6,18 * * * … coworker check --tests`,
absolute path, output to `~/.coworker/logs/harness-check.log`); move the two old scripts to
`~/.coworker/scripts/retired-20261205/`. The private app script stays in its project.

## Dropped on purpose

- The four checks listed above as meaning nothing now.
- The secrets grep and the import check: they check the code, and CI checks the code on
  every pull request (tests, lint, wheel build).
- `ruff --fix` from cron.

## Risks to check

- The suite runs in the main checkout, which other sessions share: does a run change files
  there (caches, `.pytest_cache`, `__pycache__`), or collide with a session's own run?
- Cron's environment: `PATH` (is `ruff`, `python3 -m pytest`, `systemctl --user` usable —
  `XDG_RUNTIME_DIR`?), `HOME`, no `COWORKER_DASHBOARD_PASSWORD`.
- The hook runs at every session start: reading one small JSON file must not slow it or
  break it when the file is half-written or malformed.
- The hook script is one single-quoted shell string: no single quote in the new code.
- A test run during which the machine sleeps or the suite hangs: timeout value.
- Is "session data less than 24 hours old" wrong on a day the owner does not work?
  (The result would say so, and the next session's own start writes data. Is that noise?)
- Does the installer or uninstaller need to know about the new status file?
- Are there other readers of the two old scripts or their logs (dashboard pages)?

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch7-advocate.md`. What changed from the proposal:

- **No `systemctl --user`.** It cannot reach the session bus from cron and would have
  recreated the false "dashboard down". The dashboard is asked over HTTP only; the port is
  read from the unit file and its drop-ins.
- **Tools run as `python -m ...`.** `ruff` is not on cron's `PATH`.
- **The session-data check compares two times instead of a 24-hour rule.** The database has
  14 gaps of more than a day in the last 90 days; the first session after a day off would
  have opened with a false failure. Now: the newest transcript is at most 2 hours newer
  than the newest stored message.
- **One more check: `~/.claude.json` still holds Claude Code's own state.** A file holding
  only `mcpServers` is what `coworker sync` left behind from July to December 2026.
- **The hooks check fails on an installed machine that lists no coworker hook**, which is
  what a wiped `settings.json` looks like.
- **Two result files, one module.** `harness-check.json` and `harness-tests.json`; no
  merging of one into the other. All code is in `cli_check.py`.
- **A pass costs the model nothing.** It is one line in the hook's `systemMessage` field,
  for the user. A failure, or a check that stopped running (2 hours for the quick checks,
  36 hours for tests), is told to the model too, with the words "this concerns the
  walter-worker installation on this machine, not this project … do not investigate or fix
  it unless the user asks".
- **The test result holds counts and a verdict, never pytest's output.**
- **Cron runs the code of the dashboard's own clone** (`PYTHONPATH=~/.coworker/deploy/walter-worker/src`),
  so a feature branch checked out in the main checkout cannot break the scheduled check.

Tried in a bare environment (`env -i HOME=… PATH=/usr/bin:/bin`): the quick checks pass
(4 of 4, all true on this machine); the test run takes 36 seconds and reports 1206 passed,
76 skipped. More tests are skipped there than in a full shell, so CI stays the fuller check.

Not verified: that `systemMessage` is displayed at session start. It is a documented common
field of hook output; the owner will see it, or not, in the next new session.
