---
feature: health-check
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Health Check — Design

Requirements are in the [PRD](../prd/health-check-prd.md). Decisions are in the [decision history](../decision-history/health-check-decision-history.md). Behavior below was read from the code at commit `aee499f`; each section names the files it was read from. Where the code does not meet a requirement, the gap is an Open Question. Terms shared by all walter-worker specifications are in the [glossary](../../../design/walter-worker-design.md#glossary); terms used only here are in [Terms](#terms).

## Problem Statement

Two scripts outside the repository checked the installation from cron every 30 minutes. Both asked the dashboard on a port it had left, and reported it down 3124 times between July and December 2026 while it was up. One of them ran the whole test suite every half hour and correctly reported a failing test for weeks; its output went to log files that nobody read (walter-worker PR #52). Several of their checks no longer meant anything, and one script was written to run the linter with automatic fixing in the working checkout, which would edit files there ([research](../../../research/2026-12-05-harness-loop-batch7.md)).

## Solution

The check is a command in the package, `coworker check`, so it is tested with the rest of the code and needs no copied script. Each check looks at one fact about this machine and answers pass, fail, or "does not apply here". A run writes its result to a small file, and the hook that Claude Code runs at the start of every session reads the files: a pass is one line for the user, a failure is also told to the model with a reminder that it concerns this machine and not the session's project, and a result that is too old is reported as a check that stopped running.

## User Stories

The user stories are in the [PRD](../prd/health-check-prd.md#user-stories).

## Implementation Decisions

The quick checks and the test run write two separate files, so neither has to read and rewrite the other's result (ARD-E). Every check takes the home folder as its input, which lets the tests run each check against a temporary folder. The dashboard is asked over HTTP and the tools are started as Python modules, because cron's environment has neither the user's session services nor the user's command search path (ARD-B). The repository contains no schedule: the cron lines are set up by hand on each machine (QUES-A).

## Design

### DSGN-A — The command and its result files

`coworker check` runs the four quick checks below in a fixed order: dashboard, hooks, session data, Claude Code state. A check that does not apply on this machine is skipped. The command prints one line for each check that ran, made of the run's time in square brackets, `ok` or `FAILED`, the check's name, and one sentence of detail. A skipped check prints nothing and is absent from the result (QUES-D). The exit status is 1 when any check failed and 0 otherwise, also when every check was skipped.

| Check | Name in the result | Skipped when | Details |
|---|---|---|---|
| The dashboard answers | `dashboard` | No dashboard service file is installed | DSGN-B |
| The listed hooks exist | `hooks` | The machine never installed walter-worker and lists none of its hooks | DSGN-C |
| Finished replies reach the database | `session data` | Claude Code has no session transcripts | DSGN-D |
| Claude Code's state file is intact | `claude state` | `~/.claude.json` does not exist | DSGN-E |

The run then writes `~/.coworker/status/harness-check.json`, creating the folder when needed. `coworker check --tests` runs the test run of DSGN-F instead of the quick checks, prints one line, and writes `~/.coworker/status/harness-tests.json`. Neither form reads or changes the other's file. A result is written to a temporary file in the same folder and then renamed over the old one, so a reader sees either the old result or the new one.

| Field of `harness-check.json` | Meaning |
|---|---|
| `ts` | The time of the run, in whole seconds since 1970 |
| `time` | The same time as local text, `YYYY-MM-DD HH:MM` |
| `ok` | True when no check in `checks` failed |
| `checks` | One entry per check that ran, each with `name`, `ok`, and `detail` |

The checks catch the errors they expect, such as a file that does not parse. Read from the code and not reproduced: any other error, for example a settings file that exists but may not be read, ends the command with a Python error before a result is written, so the old result stays until the session start reports it as too old (QUES-I).

This implements PRD-A and PRD-G. Read from `src/coworker/cli_check.py:143-161,190-226` and `src/coworker/cli.py:36,1593`; `tests/python/test_cli_check.py` `test_check_writes_the_result_and_exits_1_on_a_failure` and `test_check_exits_0_when_nothing_applies_or_all_pass`.

### DSGN-B — The dashboard check

The check looks for the dashboard's service file, `~/.config/systemd/user/coworker-dashboard.service`. A service file tells systemd, the Linux service manager, how to start a program; the repository ships this one in `setup/dashboard/`, and the user installs it by hand. When the file is missing, the check is skipped. The file's presence is the only test of whether a dashboard is expected: a service that the user stopped on purpose is still checked.

The port is read from the service file and from its drop-ins, the override files in the folder `coworker-dashboard.service.d/`, in name order. The last line that starts with `ExecStart=` and contains `--port` followed by a number wins; a commented line does not count. With no such line the port is 8099. The check then sends one HTTP request to `http://127.0.0.1:<port>/` and waits at most five seconds.

| Result of the request | Verdict | Detail |
|---|---|---|
| Any HTTP reply, including 401 when a password is set | Pass | `answers on port <port>` |
| No connection, or no reply in time | Fail | `no answer on port <port> (<reason>)` |

The check always asks the address `127.0.0.1`. A dashboard configured to listen only on another address would therefore be reported as not answering (inference from the code). This implements PRD-B.

Read from `src/coworker/cli_check.py:46-71` and `setup/dashboard/coworker-dashboard.service`; `tests/python/test_cli_check.py` `test_dashboard_is_skipped_without_a_unit`, `test_dashboard_that_asks_for_a_password_is_up`, `test_dashboard_port_comes_from_the_drop_in`, and `test_dashboard_that_does_not_answer_is_down`.

### DSGN-C — The hooks check

The check reads the hook commands in `~/.claude/settings.json` and keeps those that contain the path `/.coworker/analytics/hooks/`, which is where the installer puts walter-worker's hook scripts ([setup-deploy design](../../setup-deploy/design/setup-deploy-design.md), its DSGN-D). A machine counts as installed when the install manifest `~/.coworker/install-manifest.json` exists.

| What the check finds | Installed machine | Machine that never installed |
|---|---|---|
| No `settings.json` | Fail: `~/.claude/settings.json is missing` | Skipped |
| A `settings.json` that cannot be parsed, or whose hooks are not in the expected shape | Fail: `~/.claude/settings.json could not be read` | The same failure |
| No walter-worker hook listed | Fail: `no coworker hook is listed in settings.json` | Skipped |
| A listed hook names a file that does not exist | Fail: `hook file missing:` and the file names | The same failure |
| Every listed hook's file exists | Pass: `<n> hooks listed, every file is there` | The same pass |

The third row exists because an empty hook list is what a wiped `settings.json` looks like. In a command such as `python3 <path>`, only the word that holds the hooks path is tested. A leading `~` in that word is expanded; a path written with a literal `$HOME` is not, and would be reported as missing (inference from the code; the installer writes full paths). This implements PRD-C.

Read from `src/coworker/cli_check.py:34,74-93`; `tests/python/test_cli_check.py` `test_hooks_pass_when_every_listed_file_exists`, `test_hooks_fail_when_a_listed_file_is_gone`, `test_hooks_fail_when_an_installed_machine_lists_none`, and `test_hooks_are_skipped_on_a_machine_that_never_installed`.

### DSGN-D — The session-data check

The check compares two times. The first is the newest modification time among Claude Code's transcripts, the files `~/.claude/projects/<project>/<session>.jsonl`. The second is the newest message time stored in the analytics database, which is the file named by the environment variable `COWORKER_ANALYTICS_DB` or else `~/.coworker/analytics/analytics.db`. The database is opened read-only. How messages get there is in the [analytics-listener design](../../analytics-listener/design/analytics-listener-design.md).

| What the check finds | Verdict | Detail |
|---|---|---|
| No transcript | Skipped | |
| No database file | Fail | `analytics.db is missing` |
| A database with no message time that can be read | Fail | `analytics.db holds no readable message time` |
| The newest transcript is more than two hours newer than the newest stored message | Fail | `the newest transcript is <n> hours newer than the newest stored message` |
| Otherwise | Pass | `session messages are reaching analytics.db` |

Because both times are equally old after a break, days without a session pass. A stored time without a time zone is read as UTC. Messages are stored when a reply ends, so a single reply that runs longer than two hours makes the check fail while it runs; the code's own comment names this lag (QUES-C). This implements PRD-D.

Read from `src/coworker/cli_check.py:35-36,96-120`; `tests/python/test_cli_check.py` `test_session_data_is_skipped_without_transcripts`, `test_session_data_passes_after_days_without_a_session`, `test_session_data_fails_when_transcripts_run_ahead_of_the_database`, and `test_session_data_fails_without_a_database`.

### DSGN-E — The Claude Code state check

`~/.claude.json` is the file where Claude Code keeps its own state, and where `coworker sync` writes MCP servers ([core-cli design](../../core-cli/design/core-cli-design.md), its DSGN-C). The check exists because an earlier `sync` left the file holding only its `mcpServers` key (the test file's comment dates this from July to December 2026; walter-worker PR #46, `c5e29ce`, changed `sync` to keep the other keys).

| What the check finds | Verdict | Detail |
|---|---|---|
| No file | Skipped | |
| A file that is not a JSON object, after a second try half a second later | Fail | `~/.claude.json does not hold a JSON object` |
| An object with no key other than `mcpServers`, including an empty object | Fail | `~/.claude.json holds only MCP servers; the rest of Claude Code's state is gone` |
| An object with any other key | Pass | `~/.claude.json holds <n> keys` |

The second try is there because Claude Code rewrites the file about once a minute, and a read can land in the middle of a rewrite. This implements PRD-E.

Read from `src/coworker/cli_check.py:123-140`; `tests/python/test_cli_check.py` `test_claude_state_fails_when_only_mcp_servers_are_left`, `test_claude_state_passes_with_claude_codes_own_keys`, `test_claude_state_fails_on_a_file_that_does_not_parse`, and `test_claude_state_is_skipped_without_the_file`.

### DSGN-F — The test run

`coworker check --tests` works on the source checkout that the running code was loaded from, which is the folder two levels above the `coworker` package. When that folder has no `tests` folder, as with a package installed without its source, the command prints `<folder> is not a source checkout: no tests folder`, exits with status 1, and writes no result.

Otherwise it runs three commands in that folder, each with a time limit, and each tool is started as a module of the Python that runs `coworker`, not by its command name.

| Step | Command | Time limit |
|---|---|---|
| Read the commit | `git rev-parse --short HEAD` | 30 seconds |
| Lint | `python -m ruff check src tests`, without the option that fixes files | 120 seconds |
| Test | `python -m pytest tests -q -p no:cacheprovider` | 600 seconds |

ruff is the project's linter, a tool that reports style and correctness problems without running the code; pytest is its test runner. The verdict is a pass only when both pytest and ruff exit with status 0. The counts are read from the last line pytest prints. The result never contains any other part of either tool's output, so a secret printed by a failing test cannot reach the result file or a session.

| Field of `harness-tests.json` | Meaning |
|---|---|
| `ts`, `time` | The time the result was made, as in DSGN-A |
| `ok` | True when pytest and ruff both exited with status 0 |
| `repo` | The checkout's path |
| `commit` | The short commit id; when `git` fails, whatever `git` printed (QUES-G) |
| `ruff_ok` | True when ruff exited with status 0 |
| `passed`, `failed`, `skipped`, `error` | The counts from pytest's last line; a count that line does not name is absent |
| `detail` | The counts as text, or `pytest timed out after 600 s`, or `pytest printed no summary`; `; ruff reports findings` is added whenever ruff did not exit with status 0 (QUES-G) |

The command prints `[<time>] tests at <commit>: ok (<detail>)`, or `FAILED` in place of `ok`, and exits with status 1 on a failure. This implements PRD-F. The test run covers the pytest suite only; the bats suites for the shell hooks are not run.

Read from `src/coworker/cli_check.py:37,164-187,212-220`; `tests/python/test_cli_check.py` `test_test_run_records_counts_and_never_the_output` and `test_test_run_that_times_out_is_a_failure`.

### DSGN-G — What a session start shows

The installer registers `on-session-start.sh` on Claude Code's SessionStart event, which fires once when a session starts (`setup/install.sh:720` at `aee499f`). The hook's reply has two parts that matter here: `systemMessage`, a line Claude Code shows to the user, and `additionalContext`, text the model reads. The hook reads `harness-check.json` first and `harness-tests.json` second. A file that does not exist is ignored. A file is fresh when its `ts` is at most 2 hours old for the quick checks and at most 36 hours old for the test run.

| State of the result files | Shown to the user | Added for the model |
|---|---|---|
| Neither file exists | Nothing | Nothing |
| Every existing file is fresh and holds no failure | `Harness check <time>: all passed.` | Nothing |
| A fresh file holds a failure | `Harness check <time> failed: <names>.` | The same sentence, then: `This concerns the walter-worker installation on this machine, not this project. Tell the user in one line. Do not investigate or fix it unless the user asks.` |
| An existing file is not fresh | Nothing, unless the other file holds a fresh failure | `The scheduled harness check has not run since <time>. Tell the user in one line that it may have stopped.` |
| A file cannot be parsed, or lacks a field the hook reads | Nothing | `The harness check result in <status folder> could not be read. Tell the user in one line.` |

The names in a failure are the names of the failed quick checks, followed by `tests` when the test run failed. Checks that passed are not named. A file that is not fresh contributes no names: its old verdict is not shown, whether it was a pass or a failure. When one file is not fresh and the other holds a fresh failure, both the failure and the stopped-running sentence are given.

Two details do not match what a reader would expect. The time in the failure sentence and in the pass line is the `time` of the first file that exists, so a failure of the test run is reported with the time of the last quick run (QUES-E). When one file cannot be read, the hook gives only the could-not-be-read sentence, and a failure found in the other file is not named (QUES-F).

The harness sentences are placed before the notes picked for the session's feature, which come last, so that a failure is not read as part of a note. A problem with the result files never removes the rest of the hook's message. The other things this hook says, such as the session's feature and where the last session stopped, and the order of all its parts, are in the [session-hooks part of the analytics-listener design](../../analytics-listener/design/analytics-listener-design-session-hooks.md) (its DSGN-F); this section is the home of the harness-check sentences.

This implements PRD-H, PRD-I, and PRD-J. Whether Claude Code displays `systemMessage` at session start was not verified when the feature shipped (QUES-B).

Read from `src/coworker/analytics/hooks/on-session-start.sh:134-165,184-185`; `tests/hooks/on-session-start.bats`, the five cases under "the scheduled harness check" and the case "the picked notes come last, so a failing harness check is not glued onto a note".

### DSGN-H — The schedule and cron's environment

Nothing in the repository installs a schedule: `setup/install.sh`, `setup/update.sh`, and `setup/uninstall.sh` contain no cron entry and no timer at `aee499f`, and the uninstaller does not remove one. PRD-L is therefore met only on a machine where the user added the schedule by hand (QUES-A). On a machine without it, no result file exists and the session start says nothing about the check.

The schedule the code assumes is in its comments: the quick checks every half hour and the test run twice a day. The freshness limits of DSGN-G, 2 hours and 36 hours, are built on that schedule. On the owner's machine the crontab, read on 2026-12-12, holds two lines: `coworker check` every 30 minutes, and `coworker check --tests` at 06:15 and 18:15. Both set `PYTHONPATH` to the `src` folder of the dashboard's own clone, `~/.coworker/deploy/walter-worker`, and append their output to `~/.coworker/logs/harness-check.log`. With that setting, the command and the test run both use the code deployed from the main branch, so a half-finished branch in the working checkout cannot break the scheduled check (ARD-H).

Cron starts commands with the search path `/usr/bin:/bin` and without the user's session bus, the channel that `systemctl --user` needs. The command therefore never calls `systemctl`, starts ruff and pytest as modules of its own Python, and finds every file from the home folder. PR #52 records one run in such an environment: with only `HOME` and `PATH=/usr/bin:/bin` set, the four quick checks passed and the test run finished in 36 seconds. No automated test repeats this. This implements PRD-K.

Read from `src/coworker/cli_check.py:1-15`, `setup/`, the [research](../../../research/2026-12-05-harness-loop-batch7.md), and its [adversarial review](../../../research/2026-12-05-harness-loop-batch7-advocate.md).

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether the installer should add the cron lines and the uninstaller remove them | 人决定 | QUES-A |
| Whether Claude Code displays `systemMessage` at session start | AI 查 | QUES-B; PR #52 lists it as not verified |
| What this sub-feature is called, given that the code says "harness check" | 人决定 | QUES-H |
| Whether the check should also cover the Gemini CLI, OpenCode, and Cursor installations | 人决定 | UNKNOWN; the research and the pull request discuss only Claude Code |
| After an uninstall, hand-added cron lines keep calling a command that is gone | AI 查完人决定 | `docs/features/walter-worker/research/2026-12-05-harness-loop-batch7-advocate.md` (section 6); QUES-A |
| A scheduled test run and a session's own test run in one checkout can disturb each other | AI 查 | The same review (section 2); answered for the owner's machine by ARD-H |
| A reply longer than two hours makes the session-data check fail | AI 查完人决定 | QUES-C |

## Testing Decisions

Each quick check is a function of the home folder, so pytest runs it against a temporary folder with real files, a real SQLite database, and a real local HTTP server that answers 401. The test run's three commands are replaced by canned results, so the suite does not start itself. The session-start sentences are tested with bats, a test tool for shell scripts, against a temporary home folder. The cases are in the [test plan](../test-plan/health-check-test-plan.md).

## Out of Scope

How hooks are installed and what the install manifest holds belong to [setup-deploy](../../setup-deploy/design/setup-deploy-design.md). How messages reach the analytics database belongs to [analytics-listener](../../analytics-listener/design/analytics-listener-design.md). The dashboard and its Data health page belong to [analytics-dashboard](../../analytics-dashboard/design/analytics-dashboard-design.md). The parts of the session-start hook that do not concern the check belong to the [session-hooks part of the analytics-listener design](../../analytics-listener/design/analytics-listener-design-session-hooks.md).

## Further Notes

The adversarial review proposed a time limit of 300 seconds for the test run; the code uses 600. The reason for the difference is UNKNOWN.

The folder `~/.coworker/status/` and `~/.coworker/logs/` are not in the shared home layout of the parent design (its DSGN-C).

The research also planned steps on the owner's machine that are not in the repository: retiring the two old scripts and removing a third, unrelated cron line. They are recorded in the [research](../../../research/2026-12-05-harness-loop-batch7.md) and are not part of this specification.

## Alternatives Considered

Asking systemd whether the dashboard service is active was rejected: from cron the call cannot reach the session bus and fails, which would have recreated the false "dashboard down" (ARD-B). A rule that the newest stored message must be less than 24 hours old was rejected: the database had 14 gaps longer than a day in 90 days, so the first session after each break would have opened with a false failure (ARD-C). Keeping both results in one file was rejected because a quick run would have to read and rewrite the test result (ARD-E). Telling the model about every result was rejected: a pass would cost context in every session, and a failure without the reminder could send an agent in an unrelated project off to repair walter-worker (ARD-F). Running the test suite in the working checkout was rejected for the scheduled run, because a result there depends on whatever branch a session left checked out (ARD-H).

## Drawbacks

The check is only as good as the schedule a user sets up by hand. A failure reaches the user through the model: the model is asked to pass it on in one line, and nothing verifies that it does. The test run repeats most of what continuous integration already checks; its only extra is that the suite passes with this machine's Python and packages (the review, section 2). The quick checks know only Claude Code's files.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The check reports a failure that is not one | Each check is skipped where it does not apply, the port is read from the service file, a password reply counts as up, and the session-data check compares two times (DSGN-B to DSGN-E). Not mitigated for a reply longer than two hours (QUES-C) |
| The schedule stops and nobody notices | A result older than its limit is reported as stopped, not as passed (DSGN-G). Not mitigated on a machine where the check never ran: no file, no message (QUES-A) |
| An agent in an unrelated project starts repairing walter-worker | The failure sentence says it concerns this machine, not this project, and not to investigate or fix it unless the user asks (DSGN-G) |
| Test output with a secret reaches a session | The result holds counts and a verdict only (DSGN-F) |
| A half-written result breaks the session start | Results are written by rename, and an unreadable file costs one sentence, not the hook's message (DSGN-A, DSGN-G) |
| The scheduled run tests a half-finished branch | The owner's cron lines point Python at the dashboard's own clone (DSGN-H, ARD-H); nothing in the repository enforces this |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | Nothing in the repository schedules the check, so PRD-L holds only where the user added cron lines by hand, and an uninstall leaves those lines behind. Should the installer add and remove them, or is the schedule meant to stay a manual step that a how-to document describes? | `setup/` holds no cron entry or timer at `aee499f`. The review (section 6) says the installer and uninstaller do not touch the crontab and calls the leftover lines "a manual step to note". | cicidi | no |
| QUES-B | Does Claude Code display `systemMessage` at session start? If it does not, a pass is invisible, and a stopped check reaches the user only if the model passes it on. | Not verified: PR #52 says so, and the research leaves it to the owner's next new session. The research says that Claude Code's hooks reference documents the field as common to all hooks; this was not checked again here. | cicidi | no |
| QUES-C | A reply that runs longer than two hours makes the session-data check fail until it ends, because messages are stored when a reply ends. Raise the limit, or compare against something that advances during a reply? | Read from `src/coworker/cli_check.py:35-36,117-119` at `aee499f`; the code comment names the lag. Not reproduced. | cicidi | no |
| QUES-D | A skipped check is absent from the output and the result, so a reader cannot tell "skipped" from "not a check", and a machine where every check is skipped is shown `all passed`. The review asked that a skipped dashboard check be recorded as skipped. Record skipped checks? | Read from `src/coworker/cli_check.py:155-161` at `aee499f`; the review, section 4. | cicidi | no |
| QUES-E | The failure sentence carries the time of the quick result even when only the test run failed, and the pass line names only the quick result's time. Give each result its own time? | Read from `on-session-start.sh:146,154,162` at `aee499f`; the bats case for a failure uses one time for both files, so it does not show this. | cicidi | no |
| QUES-F | When one result file cannot be read, a failure recorded in the other file is not named; the model is told only that a result could not be read. Report both? | Read from `on-session-start.sh:138-165` at `aee499f`: the read error leaves the loop before the failure sentence is built. Not reproduced. | cicidi | no |
| QUES-G | The test run says `ruff reports findings` whenever ruff does not exit with status 0, also when ruff is not installed or ran out of time, and the `commit` field holds `git`'s error text when `git` fails. Say what happened instead? | Read from `src/coworker/cli_check.py:164-187` at `aee499f`. Not reproduced. | cicidi | no |
| QUES-H | This folder is named `health-check`, while the code, the result files, and the session-start sentences say "harness check", and the review advised against the word "health" because the dashboard has a Data health page and a `/api/v2/health` request. Which name should the specification use? | The folder name was given for this backfill; the code was not renamed. The review, section 5. | cicidi | no |
| QUES-I | An error a check does not expect ends the command with a Python error and no result, so the fault shows up two hours later as "has not run", without its cause. Catch it and record a failed check instead? | Read from `src/coworker/cli_check.py:46-58,74-84,98-101,155-161` at `aee499f`. Not reproduced. | cicidi | no |

## Reversibility

The command changes nothing except its two result files. Removing the cron lines stops the scheduled runs; within 2 hours, or 36 hours for the test run, the session start reports the check as stopped, and deleting `~/.coworker/status/harness-check.json` and `harness-tests.json` makes it say nothing. A result is overwritten by the next run, and no history is kept in the result files. Removing the feature from the code needs the harness block of the session-start hook removed as well; the installer copies the hook, so an update deploys that change.

## Terms

| Term | Meaning |
|---|---|
| Harness check | The code's name for this feature: the quick checks and the test run that `coworker check` performs |
| Quick checks | The four checks that `coworker check` runs without a flag |
| Test run | `coworker check --tests`: ruff and pytest in the source checkout |
| Result file | `harness-check.json` or `harness-tests.json` under `~/.coworker/status/` |
| Fresh | Said of a result file whose time is within its limit: 2 hours for the quick checks, 36 hours for the test run |
| cron | The Unix service that starts commands at set times, from a per-user table called the crontab |
| systemd user service | A program that systemd, the Linux service manager, keeps running for one user; described by a service file under `~/.config/systemd/user/` |
| Drop-in | A file in `<service file>.d/` that overrides lines of the service file |
| SessionStart hook | A hook on Claude Code's SessionStart event, which fires once when a session starts |
| `systemMessage` | A field of a hook's reply that Claude Code shows to the user |
| `additionalContext` | A field of a hook's reply whose text the model reads |
| Source checkout | A folder holding the repository's files, including `tests/`, as opposed to an installed package |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written from the code at `aee499f`, after PR #52 shipped; gaps recorded as QUES-A to QUES-I (ARD-I) |
