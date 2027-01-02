---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — PRD: the health check

This is a part of the [install and uninstall PRD](install-and-uninstall-prd.md). It holds the requirements for `ww check`, the command that says whether the walter-worker installation on this machine still works. The behavior is in the [design part](../design/install-and-uninstall-design-health-check.md). The code and its messages call it the harness check.

Identifiers continue from the part [settings and switches](install-and-uninstall-prd-settings.md), which ends at PRD-AA.

## Overview

Two scripts outside the repository used to check the installation every 30 minutes. They asked the dashboard on a port it no longer used and reported it down 3124 times while it was up. The one true thing they found, a failing test, was written to a log that nobody read (walter-worker PR #52). `ww check` replaces them: it runs on a schedule, and the next session start shows its result.

It is not the dashboard's Data health page, which shows how completely each field is recorded and belongs to [analytics-dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The check is true | It fails only when the thing it names is broken on this machine, and passes only when it looked |
| The result is seen | The newest result reaches the user at the next session start, without opening a file |
| A pass costs nothing | A passing result adds no words to what the model reads |
| A silent stop is noticed | When the scheduled runs stop, the next session says so and does not repeat the last pass |

## User Stories

- As a developer who never opens logs, I see the last check result when I start a session, so that I learn about a broken installation the same day.
- As a developer in an unrelated project, I get a failed check in one line, and the agent goes on with my task and does not start to repair walter-worker.
- As a developer who takes days off, I am not met by a false alarm in the first session after the break.
- As a maintainer, I learn twice a day whether the tests pass with this machine's Python and packages, and the test output is copied nowhere.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-AB | `ww check` runs the quick checks and prints one line per check: the time, the verdict, the check's name and one short sentence. A check that does not apply on this machine is skipped and named as skipped; it neither passes nor fails. A check that breaks is a failed check. The exit status is 1 when a check failed, and 0 otherwise. |
| PRD-AC | The dashboard check asks the dashboard on the port its service is set to, not on a fixed one, and counts a reply that asks for a password as up. It is skipped when no dashboard service is installed. |
| PRD-AD | The hooks check covers the hooks of the plugin and those of the old install. It fails when a listed hook names a file that does not exist, when an installed machine lists no walter-worker hook at all, and when the user's settings keep Claude Code from running them. |
| PRD-AE | The session-data check fails when a reply that ended more than two hours ago is missing from the analytics database. Only Claude Code's stored replies count for this; what another tool stored does not. Days without a session, a session that was only opened, and a reply that is still running are not failures. |
| PRD-AF | The Claude Code state check fails when `~/.claude.json` holds nothing but MCP servers (the outside tools Claude Code can call), or cannot be read as a JSON object. |
| PRD-AG | `ww check --tests` runs the linter and the test suite of a source checkout and changes no source file. The result holds the checkout, the commit, the counts and a verdict, never the tools' output. A run that takes longer than its time limit is a failure and is stopped with every process it started. |
| PRD-AH | Each run writes its result and its time to a file under `~/.ww/status/`. A reader never sees half a file. The quick checks and the test run do not overwrite each other's result. |
| PRD-AI | At session start, when every recent result passed, the user sees one line and the model gets nothing. When no check ever ran, nothing is shown. A run in which every check was skipped is not called passed. |
| PRD-AJ | At session start, a failure names the failed checks, with the time of their own run, to the user and to the model. The model is told that it concerns this machine's installation and not the session's project, and not to investigate or fix it unless the user asks. |
| PRD-AK | A result that is too old is never shown as a pass or a failure. When the check had time to run and did not, the session start says that it may have stopped; a machine that was off or asleep does not count as such a case. A result that cannot be read is reported, and the rest of the session-start message stays. The user is told of both in every folder, not only in a catalog project. |
| PRD-AL | The quick checks work in the bare environment of a scheduler, where the command search path is only `/usr/bin:/bin` and the user's session services cannot be reached. |
| PRD-AM | On a machine where the services are installed, the quick checks run every half hour. The test run is added, twice a day, only where the user names a source checkout. |
| PRD-AY | A service started from a Claude session uses the system's own `rm`, not the stand-in that guards Claude's commands. |
| PRD-BC | Where OpenCode is installed and its support is on, the check fails when OpenCode was used on its screen without walter-worker's plugin. The plugin leaves a mark for this, which holds nothing of a session. It neither delays nor stops OpenCode, also when it cannot be written. The message says that the edit gate and the PR mode are off, and what to do. The check opens no conversation. Of OpenCode's settings, which can hold a key, it uses only the place of the plugin. It is skipped when it cannot be sure (cicidi/walter-worker#285). |
| PRD-BD | The same check fails when OpenCode was used while its plugin, the hook scripts or the skills were of another version than `ww`, whichever of the two is the older one. The message gives the one command that brings them together. The check changes nothing itself. It is quiet when `ww` was built from a checkout of the user's own (cicidi/walter-worker#297). |
| PRD-BI | Where the support for OpenCode is on, the check fails when a session of OpenCode that stopped changing more than two hours ago is missing from the analytics database, or changed after what is stored of that same session. A session that changed within the two hours may be in a turn, and is not judged; sub-agents count in the session that started them. The message names `ww analytics once` and how to update OpenCode's plugin, for a plugin of another version imports nothing. The check changes nothing itself. It is skipped when the support for OpenCode is off, `coworker.yaml` cannot be read, or there is no `opencode.db` (cicidi/walter-worker#336). |

## Out of Scope

- Repairing what a check finds.
- Looking for secrets and import errors in the code. The project's CI does that on every pull request.
- The bats suites (tests of the shell hooks) in the scheduled test run.
- Checks of a Cursor installation, and of anything in OpenCode but what PRD-BC, PRD-BD and PRD-BI name.

## Resources Needed

- **Limits:** The session-start hook is one shell string in single quotes, so the code added to it contains no single quote.
- **Preferences:** One result, seen where the user already looks. No raw tool output in a result.
- **Time:** not apply. The owner set no deadline.
- **Resources:** for the test run, a walter-worker source checkout.
- **Tools:** `git`; `pytest` and `ruff`, or `uv`, which fetches them; `pytest` and `bats` for the tests.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First version: PRD-AB to PRD-AM, from the draft in walter-worker PR #141, checked against the code at `07fe388` |
| 0.2 | 2026-12-26 | PRD-AY added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.3 | 2026-12-26 | PRD-AB, PRD-AI, PRD-AJ, PRD-AK say what the answers to QUES-H to QUES-M decided |
| 0.4 | 2026-12-27 | PRD-AD, PRD-AE, PRD-AG: hooks that are turned off, replies of another tool, a run that is given up (ARD-AL) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.6.0 | 2026-12-28 | PRD-BC: the plugin in OpenCode; OpenCode is no longer out of scope (cicidi/walter-worker#285) |
| 0.6.1 | 2026-12-28 | PRD-BC: the check takes the place of the plugin from OpenCode's settings |
| 0.7.0 | 2026-12-28 | PRD-BD: one version of walter-worker in OpenCode and in `ww` (cicidi/walter-worker#297) |
| 0.8.0 | 2027-01-02 | PRD-BI: the check `opencode data` for sessions of OpenCode that were not imported (cicidi/walter-worker#336) |
