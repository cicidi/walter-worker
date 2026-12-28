---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — PRD: settings and switches

This is a part of the [install and uninstall PRD](install-and-uninstall-prd.md). It holds what the owner asked for on 2026-12-23, in a list of fixes. The goal of the list was that walter-worker runs the same on a personal and a company computer and replaces an older harness. The list itself is not kept in this repository. An agent session received it on 2026-12-25; comments in the code and in the tests name its items (for example `PRD 2026-12-23 P1-8`), and tracker issue cicidi/agent-job-tracker#100 holds that session's handoffs. This part was written on 2026-12-25, after the code was merged (walter-worker PR #144), so it records requirements that are already met.

**Identifiers go on from the entry file,** which ends at PRD-P. This part now holds PRD-V, PRD-Z and PRD-AA.

The behavior is in the [design](../design/install-and-uninstall-design.md): DSGN-G for the profile, DSGN-B for the message, DSGN-H for the old uninstall script. PRD-Z and PRD-AA have no decision record of their own; what led to them is in the Overview below.

## Overview

The entry file asks that the same harness runs on every machine and that a machine's data stays on it (PRD-A, PRD-C). The owner's list named gaps in the settings, the model calls, the hooks and the install. This part holds the gaps of the install; the others moved to the features they belong to ([Moved requirements](#moved-requirements)).

An option typed at install decided whether a machine got the owner's personal skills from the opencode and cursor script, and only the links that install left behind recorded the choice. The owner's list asked that the machine's profile, work or personal, decides it.

A hook (a script that Claude Code runs at a fixed moment, such as the start of a session) did nothing and said nothing when it found no `ww` program. The old uninstall script offered to restore a saved copy of the Claude Code settings, and that copy was not safe to restore.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The same install on a work and a personal machine | The personal skills are linked only where the profile is `personal` |
| A broken install is seen | A hook that cannot work says so |

## User Stories

- As the owner, I install the same way on my work computer and on my personal one, and my personal skills appear only on the second.
- As a user whose `ww` program is missing, I am told so when I come back to a session, instead of having hooks that silently do nothing.

## Functional Requirements

| ID | Item of the list | Requirement |
|---|---|---|
| PRD-V | P0-2 | The opencode and cursor script links the owner's personal skills only on a machine whose profile is `personal`. The profile is `work` unless the user sets it. |
| PRD-Z | P1-3 | When no `ww` program built by walter-worker is found, the hook at the start of a session that was resumed, cleared or compacted tells the user so. A new session builds the program instead, and the other hooks still do nothing. No hook ever runs a `ww` or `coworker` program that it finds on the `PATH`, the list of folders the shell searches for programs. |
| PRD-AA | P1-6, P3-3 | The old uninstall script restores no saved copy of the Claude Code settings. Files of the old install that walter-worker cannot safely delete are listed for the user to delete by hand. |

The second column names the item of the owner's list, as the comments in the code and the tests do.

## Moved requirements

On 2026-12-25 eight requirements moved to the features whose code they describe, with their tasks and cases ([parent ARD-C](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-c)). An old id is not used again here. Older commits, pull requests and tracker notes name the old ids.

| Old ids here | Now in | New ids there |
|---|---|---|
| PRD-Q; IMPL-O, IMPL-P; TST-W, TST-Z, TST-AI | [core-cli](../../core-cli/prd/core-cli-prd-settings.md) | PRD-O; IMPL-M, IMPL-N; TST-W, TST-Z, TST-AA |
| PRD-R; IMPL-O; TST-X, TST-AI | [core-cli](../../core-cli/prd/core-cli-prd-settings.md) | PRD-P; IMPL-M; TST-X, TST-AA |
| PRD-S; IMPL-O; TST-Y | [core-cli](../../core-cli/prd/core-cli-prd-settings.md) | PRD-Q; IMPL-M; TST-Y |
| PRD-T; IMPL-Q; TST-AA | [memory-platform](../../memory-platform/prd/memory-platform-prd.md) | PRD-K; IMPL-S; TST-Y |
| PRD-U; IMPL-Q; TST-AB | [memory-platform](../../memory-platform/prd/memory-platform-prd.md) | PRD-L; IMPL-S; TST-Z |
| PRD-W; IMPL-S; TST-AD | [feature-system](../../feature-system/prd/feature-system-prd.md) | PRD-R; IMPL-K; TST-W |
| PRD-X; IMPL-U; TST-AE | [feature-system](../../feature-system/prd/feature-system-prd.md) | PRD-S; IMPL-M; TST-X |
| PRD-Y; IMPL-T; TST-AF | [feature-system](../../feature-system/prd/feature-system-prd.md) | PRD-T; IMPL-L; TST-Y |
| DSGN-M; QUES-E | [core-cli](../../core-cli/design/core-cli-design-settings.md) | DSGN-K; QUES-Y |
| QUES-F | [memory-platform](../../memory-platform/design/memory-platform-design.md#open-questions) | QUES-S |

## Out of Scope

The settings file and its commands, the model switch, the edit gate and the skill settings: see [Moved requirements](#moved-requirements).

## Resources Needed

- **Limits:** The hooks cannot import the `ww` package.
- **Preferences:** Privacy first, as in the entry file.
- **Time:** not apply. The owner set no deadline.
- **Resources:** not apply. The work needs no machine or service beyond the ones the entry file names.
- **Tools:** `pytest` and `bats` for the tests.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: PRD-Q to PRD-AA |
| 0.2 | 2026-12-25 | PRD-T: `off` stops cloud models only, by the owner's decision (QUES-F) |
| 0.3 | 2026-12-25 | PRD-Q to PRD-U and PRD-W to PRD-Y moved to core-cli, memory-platform and feature-system (parent ARD-C) |
| 0.4 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
