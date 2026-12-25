---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Feature Notes and Session Start (PRD)

This page is a part of the [memory-platform PRD](memory-platform-prd.md). It adds the requirements PRD-K to PRD-M for the notes that are picked for a feature and given to a new session. How the code meets them today is in the [feature-notes design part](../design/memory-platform-design-feature-notes.md). The requirements were written on 2026-12-12 from behaviour that shipped in walter-worker PRs #50, #53, #54 and #55 and from the research record of 2026-12-05, and were checked against the code at commit `aee499f`.

## Overview

Capture stores lessons after every session, and for months nothing told the next session that they exist. PR #50 states that recall ran in about 3% of sessions. The owner asked on 2026-12-05 for stored notes to be looked up in the background when a feature is created or activated, and for the useful ones to reach the session quietly. A feature is a named piece of work with a description and a list of projects. A note is a stored lesson as it is shown to a session.

The feature adds a command that shows which notes a feature gets, a saved file of those notes, and two additions to the text a session receives when it starts.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| The owner can judge the notes before any session receives them | `coworker memory feature-notes FEATURE` prints the notes and changes nothing on disk |
| A new session knows that earlier notes exist | On a machine where capture has run, the text a Claude Code session receives at start says how to search them |
| A session on a feature starts with that feature's notes | After the feature is activated, a new session on it receives at most five short notes, each marked as possibly outdated |
| Giving notes to sessions does not distort the store | Picking notes for a feature does not change any note's use count |

## User Stories

As a developer, I want to see which stored notes would be given to sessions on my feature, so that I can decide whether they are good enough before anything is switched on.

As a developer starting a session on a feature, I want the rules I stated in earlier sessions on that feature in front of the agent, so that I do not repeat them.

As a developer, I want to turn the notes off with one step, so that a bad set of notes does not follow me into every session.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-K | `coworker memory feature-notes FEATURE` shows the notes that sessions on the feature are given, with the search text and scores used, and writes nothing. With `--write` it saves them to a file of their own, replaced in one step. A search that fails or finds nothing never clears a saved file. An unknown feature is an error. |
| PRD-L | Notes are picked only from the projects the feature lists. Only notes that state something the user said are picked, unless the user asks for all kinds. A note that repeats one already picked is left out, including the same note stored in two languages. At most five notes are picked by default, and each is cut to a short line. |
| PRD-M | A new Claude Code session is told how to search notes from earlier sessions when such notes exist on the machine. A session whose folder names a feature also receives that feature's saved notes, at most five, with the date they were saved and a warning that a note can be out of date. One switch turns both the saving and the giving of notes off. Neither step may fail or slow the start of a session. |

## Out of Scope

Correcting wrong project labels on stored notes, storing the feature's name with each note at capture, and refreshing the notes on a timer were proposed in the research record and are not required here; they are open questions QUES-V and QUES-X in the [design](../design/memory-platform-design-open-questions.md). Writing notes into `CLAUDE.local.md` is not done (decision ARD-S). Creating and activating a feature belongs to the [core CLI](../../walter-worker/features/core-cli/prd/core-cli-prd.md). Giving the hint or the notes to an OpenCode session is not required here (QUES-AB).

## Resources Needed

The vector store of the entry PRD, with `DEEPSEEK_API_KEY` set, because the store's client cannot be built without it. Claude Code with the SessionStart hook that the installer registers. Tests are `tests/python/test_inject.py` and `tests/hooks/on-session-start.bats`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-K, PRD-L and PRD-M, backfilled from PRs #50, #53, #54 and #55 at `aee499f` |
