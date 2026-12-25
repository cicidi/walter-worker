---
feature: health-check
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Health Check — PRD

## Overview

`coworker check` answers one question: does the walter-worker installation on this machine still work. It is meant to be run by cron, the Unix service that starts commands on a schedule. Without a flag it runs four quick checks: the dashboard answers, the hooks that Claude Code is told to run exist, finished replies still reach the analytics database, and Claude Code's own state file was not emptied. With `--tests` it runs the linter and the test suite of the source checkout instead. Each run writes a small result file, and the hook that runs at the start of every Claude Code session reads those files, so the user sees the result where they already look instead of in a log nobody opens.

The code calls this the harness check: the result files are `harness-check.json` and `harness-tests.json`, and the sentences shown at session start say "Harness check". This folder is named `health-check`; the name is an open question (design QUES-H). It is not the dashboard's Data health page, which shows how completely each field is recorded and belongs to the [analytics-dashboard](../../analytics-dashboard/prd/analytics-dashboard-prd.md) feature.

The [design](../design/health-check-design.md) states how the command behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `aee499f`. The feature was added by walter-worker pull request #52 (`8dc4afa`), merged on 2026-12-05. Terms such as hook are in the [glossary](../../../design/walter-worker-design.md#glossary).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| The check is true | A check reports a failure only when the thing it names is broken on this machine, and reports a pass only when it looked. The two scripts it replaces reported the dashboard down 3124 times while it was up (PR #52) |
| The result is seen | The newest result reaches the user at the start of the next session, without the user opening a file |
| A pass costs nothing | A passing result adds no words to what the model reads at session start |
| A silent stop is noticed | When the scheduled runs stop, the next session says so instead of repeating the last pass |

## User Stories

As a developer who never opens cron logs, I want the last check result shown when I start a session, so that I learn about a broken installation the same day.

As a developer working in an unrelated project, I want a failed check to be reported in one line and left alone, so that the agent does not start repairing walter-worker instead of doing my task.

As a developer who takes days off, I want the check to stay quiet when nothing happened, so that the first session after a break does not open with a false alarm.

As a maintainer, I want to know twice a day whether the test suite passes with this machine's Python and packages, without the test output being copied anywhere.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | `coworker check` runs the quick checks and prints one line per check with the time, the verdict, the check's name, and one short sentence. A check that does not apply on this machine is skipped: it is neither a pass nor a failure. The exit status is 1 when any check failed and 0 otherwise. |
| **PRD-B** | The dashboard check asks the dashboard on the port its service is configured for, not on a fixed port, and counts a reply that asks for a password as up. It is skipped when no dashboard service is installed. |
| **PRD-C** | The hooks check fails when a walter-worker hook listed in Claude Code's settings names a file that does not exist, and when an installed machine lists no walter-worker hook at all. |
| **PRD-D** | The session-data check fails when session transcripts are clearly newer than the newest message stored in the analytics database. Days without any session are not a failure. |
| **PRD-E** | The Claude Code state check fails when `~/.claude.json` holds nothing but MCP servers or cannot be read as a JSON object. |
| **PRD-F** | `coworker check --tests` runs the linter and the test suite in the source checkout the command runs from, without changing source files. Its result holds the checkout, the commit, the counts, and a verdict, and never the tools' output. A run that exceeds its time limit is a failure. |
| **PRD-G** | Each run writes its result, with the time of the run, to its own file under `~/.coworker/status/`, in a way that never leaves a reader with half a file. The quick checks and the test run do not overwrite each other's result. |
| **PRD-H** | At session start, when every result is fresh and passed, the user is shown one line and nothing is added to what the model reads. When no check ever ran, nothing is shown. |
| **PRD-I** | At session start, a failure names the failed checks to the user and to the model, and tells the model that it concerns the walter-worker installation on this machine and not the session's project, and that it is not to investigate or fix it unless the user asks. |
| **PRD-J** | A result older than its limit is reported as a check that stopped running, never as a pass or a failure. A result file that cannot be read is reported and does not remove the rest of the session-start message. |
| **PRD-K** | The command works in cron's environment, where the command search path is only `/usr/bin:/bin` and the user's session services cannot be reached. |
| **PRD-L** | The quick checks run every half hour and the test run twice a day, without the user starting them. |

## Out of Scope

Repairing what a check finds: the command only reports. Checking the code itself for secrets or import errors, which the project's continuous integration does on every pull request (PR #52's research). The bats suites for the shell hooks, which the scheduled test run does not include. The dashboard's Data health page. Checks for Gemini CLI, OpenCode, or Cursor installations. Sending the result anywhere outside the machine.

## Resources Needed

Python 3.10 or later with Click. For the test run: a source checkout of walter-worker with `git`, and the `ruff` and `pytest` Python modules. For the schedule: cron, or another scheduler the user sets up. The pytest suite `tests/python/test_cli_check.py` and the bats suite `tests/hooks/on-session-start.bats` are the regression net.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written from the code at `aee499f`, after PR #52 shipped (ARD-I) |
