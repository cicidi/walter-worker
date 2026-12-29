---
feature: feature-system
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — PRD: the PR mode

This is a part of the [feature system PRD](feature-system-prd.md). The behavior is in the [design part](../design/feature-system-design-pr-mode.md). Identifiers continue from the part [the standing rules](feature-system-prd-standing-rules.md), which ends at PRD-AB.

## Overview

A pull request (PR) asks for a branch to be merged into the main line of a repository on GitHub. The owner wants to be asked before Claude opens or merges one, but not in every session: when a piece of work has been handed over whole, each question only holds it up.

The PR mode is a switch with two positions. In `ask`, Claude Code stops at such a call and waits for the user's yes. In `auto`, the call goes on. The mode can be set for one session or for a whole repository, and the status line shows it. Before this, the wish was only a written rule, and a session could overlook it.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| No pull request without the user | In `ask`, no call of the kinds in PRD-AI runs before the user has said yes |
| No question where none is wanted | In `auto`, and for commands that open or merge nothing, the PR mode asks nothing. The exception is a call that names a repository which is itself set to `ask` (PRD-AE) |
| The user knows which mode holds | The status line shows the mode and what set it |

## User Stories

- As a developer who reviews every pull request, I want to set a repository to `ask`, so that Claude stops before it opens or merges one and nothing reaches GitHub without my yes.
- As a developer who handed over a whole task, I want no question by default, so that the work is finished without me.
- As a developer with a small repository of my own, I want to set the mode for that repository, so that I need not do it in each session.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-AC** | In the mode `ask`, a call that opens or merges a pull request waits for the user's yes, whatever permission mode Claude Code is in. In the mode `auto` it goes on, except as PRD-AE says. Codex and OpenCode cannot ask the user in the middle of a call, so there the call is refused in `ask` (ARD-Y, ARD-Z). |
| **PRD-AD** | The mode is set for one session, or for one repository with all its git worktrees. The session's setting wins over the repository's. Each can be dropped again. |
| **PRD-AE** | With neither setting, the mode is `auto` in a project of the project catalog and outside any repository (ARD-V, ARD-X). Another repository is left alone until a mode is set. When the session has no mode, a call that names another repository follows that repository's setting, and without one the mode of the folder it runs in. Outside any repository that is the folder the session is in. |
| **PRD-AF** | The user switches the mode by typing `/pr-mode`, in Codex `pr-mode` without the slash, or in Claude Code with a keyboard shortcut. The switch holds from the next call on, starts no turn of the model, and is answered with the mode that now holds. |
| ~~**PRD-AG**~~ | Dropped by ARD-W: a tool call that would change the mode is not held back any more. |
| **PRD-AH** | walter-worker's status line shows the mode and whether the session, the repository or the default set it. It shows nothing where nothing is checked. |
| **PRD-AI** | The calls are found in the forms Claude uses: the GitHub command line program `gh`, its `api` command, the GitHub tools of an MCP server, and shell scripts and other shells that run `gh`. What another program sends by itself, such as `curl` or a Python program, is not found (ARD-T). A command that only mentions such a call goes on. |
| **PRD-AJ** | The settings stay on the machine and are never part of a repository. While a settings file that cannot be read is there, a project without a mode asks (ARD-V). |

## Out of Scope

- Stopping a program that hides the call on purpose. The PR mode stops mistakes; it is not a security boundary (design QUES-T).
- Pushes, comments, reviews and closing a pull request.
- AI tools other than Claude Code, Codex and OpenCode.
- A place in the list that Shift+Tab goes through, and a mode in the status line that can be clicked (ARD-S).

## Resources Needed

- Limits: the hooks use only Python's standard library.
- Preferences: the owner asked for the shortcut Ctrl+P, then R.
- Time: not apply; the work is done.
- Resources: not apply.
- Tools: Claude Code with the walter-worker plugin. For the status line, `ww statusline on` ([core CLI](../../core-cli/design/core-cli-design.md) DSGN-J).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Written from the code at `f723df5a`, after walter-worker PRs #177 and #180 |
| 0.2 | 2026-12-26 | PRD-AG, PRD-AI and PRD-AJ are met: the sentences about the gaps are gone (IMPL-T) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-27 | PRD-AE, PRD-AJ and the user stories: the default is `auto` (ARD-V) |
| 0.4.0 | 2026-12-27 | PRD-AG dropped (ARD-W) |
| 0.5.0 | 2026-12-27 | PRD-AE: in `auto` a call that names another repository, or runs outside any, goes on (ARD-X) |
| 0.6.0 | 2026-12-27 | PRD-AC, PRD-AF: the mode in Codex (ARD-Y) |
| 0.7.0 | 2026-12-28 | PRD-AC, PRD-AF: the mode in OpenCode (ARD-Z) |
| 0.7.1 | 2026-12-28 | PRD-AF: in OpenCode only the command `/pr-mode` (ARD-Z) |
