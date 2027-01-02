---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — PRD

## Overview

walter-worker is a Python package and a set of shell scripts that set up and support AI coding tools on a developer's machine. Its command-line tool is `ww` (PRD-X). It keeps the configuration of Claude Code, Gemini CLI, and OpenCode in one place, deploys skills into those tools and Cursor, records sessions and shows them on a local dashboard, remembers lessons across sessions, and can run an unattended review loop.

This is the parent document: each area has its own specification, listed in Functional Requirements, and this page states only the requirements that span them. The [parent design](../design/walter-worker-design.md) holds the module map and the glossary used by every area. Facts were checked against the code at commit `a0f4ce0`.

The older product documents were deleted on 2026-12-26; their last version is at `07fe388` ([ARD-L](../decision-history/walter-worker-decision-history.md#ard-l)).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| One place for AI tool configuration | `ww sync` brings Claude Code, Gemini CLI, and OpenCode to the same MCP servers and permissions |
| Nothing of the user's is lost | No walter-worker command deletes or overwrites a user file without a backup the user can restore |
| Every shipped module is specified | Each area below has the five specification documents, and each passes the spec checks |

## User Stories

As a developer setting up a machine, I want one installer and one command-line tool, so that every AI tool I use shares the same configuration and skills.

As a maintainer, I want one specification per area, so that a change to one area can be checked against its own contract.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | Installing, updating, and uninstalling are reversible and touch only what walter-worker wrote; see [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd.md). |
| **PRD-B** | Configuration is defined once and synced into each AI tool without removing the user's own entries, and walter-worker's own settings are in one file; see [core-cli](../../core-cli/prd/core-cli-prd.md). |
| **PRD-C** | Work spanning projects is recorded as a feature and activated per project; see [feature-system](../../feature-system/prd/feature-system-prd.md). |
| **PRD-D** | Sessions are recorded locally and shown on a local dashboard; see [analytics-listener](../../analytics-listener/prd/analytics-listener-prd.md) and [analytics-dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md). |
| **PRD-E** | Lessons are kept across sessions and curated; see [memory-platform](../../memory-platform/prd/memory-platform-prd.md). |
| **PRD-F** | An unattended review loop can run against a project and reports failures honestly; see [autoworker](../../autoworker/prd/autoworker-prd.md). |
| **PRD-G** | No component blocks or noticeably slows an AI tool's session because of its own failure. |
| **PRD-H** | Session content leaves the machine only where an area documents it. |
| **PRD-I** | One session leads each feature: it knows where the feature stands, and a team of sessions can work on it in its checkout; see [walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd.md). |
| **PRD-Q** | walter-worker brings the tmux it needs, already set up and with sessions that come back after a restart; see [tmux](../../tmux/prd/tmux-prd.md). |
| **PRD-R** | The user sees the state of a session under its prompt, in a browser and in a terminal, with the same figures; see [ui](../../ui/prd/ui-prd.md). |
| **PRD-X** | The product is called walter-worker and its program `ww`. Everything it shows, writes and installs says `ww`. The older name `coworker` still works, tells a person at a terminal about the new one, and will be removed (ARD-P). |

PRD-J to PRD-P, about the repository's own checks, tests and scripts, are in the part [developer tooling](walter-worker-prd-dev-tooling.md). PRD-Y and PRD-Z, with the list of everything walter-worker offers its user, are in the part [feature list](walter-worker-prd-feature-list.md). PRD-AA and PRD-AD, about Codex and other agents, are in the part [agents beside Claude Code](walter-worker-prd-other-agents.md). PRD-AE to PRD-AS, about `AGENTS.md` and `AGENTS.local.md`, are in the part [the project's two files](walter-worker-prd-project-files.md).

## Out of Scope

The terminal program itself (WezTerm) and the shell belong to the computer-config repository. Skills themselves are written in the-super-lab repository; walter-worker only deploys them.

## Resources Needed

Python 3.11 or later, bash, and git. Optional: mem0 and its dependencies for memory, FastAPI and uvicorn for the dashboard, the `claude` command for the review loop. API keys for a language-model provider where an area says so.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft by another agent (never committed) |
| 0.2 | 2026-11-24 | Written as the parent entry: links every sub-feature and every legacy PRD part; requirements span sub-features only (ARD-A) |
| 0.3 | 2026-12-25 | PRD-A names install-and-uninstall; PRD-I added for walter-worker-swarm; four features moved under this one (ARD-C) |
| 0.4 | 2026-12-25 | Part added: developer tooling, PRD-J to PRD-P; the Python version is 3.11, as `pyproject.toml` says |
| 0.5 | 2026-12-26 | The older product documents and the two features outside walter-worker are no longer named (ARD-L) |
| 0.6 | 2026-12-26 | The areas are features at the top level (ARD-M) |
| 0.7 | 2026-12-26 | PRD-Q (tmux) and PRD-R (ui) added; tmux and the status line are no longer out of scope (ARD-O) |
| 0.8 | 2026-12-26 | PRD-X added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.9 | 2026-12-26 | PRD-X: `coworker` goes (ARD-P) |
| 0.10 | 2026-12-26 | PRD-X: what is shown and installed says `ww` |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.0 | 2026-12-27 | Part added: feature list, PRD-Y and PRD-Z (ARD-R) |
| 0.12.0 | 2026-12-28 | Part added: agents beside Claude Code, PRD-AA (ARD-S) |
| 0.12.1 | 2026-12-28 | PRD-AD is named, in the part on agents beside Claude Code |
| 0.13.0 | 2026-12-28 | Part added: the project's two files, PRD-AE to PRD-AQ (cicidi/walter-worker#286) |
| 0.13.1 | 2026-12-28 | The part on the project's two files goes to PRD-AR (cicidi/walter-worker#286) |
| 0.13.2 | 2026-12-28 | The part on the project's two files goes to PRD-AS (cicidi/walter-worker#286) |
