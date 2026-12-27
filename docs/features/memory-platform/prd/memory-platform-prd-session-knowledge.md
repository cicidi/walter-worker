---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Memory Platform — PRD: the knowledge commands

This is a part of the [memory platform PRD](memory-platform-prd.md). It says in full what PRD-G there asks for in one line. The behavior today, including where the code does not meet a requirement, is in the [design part](../design/memory-platform-design-session-knowledge.md). Identifiers continue from the entry file, which ends at PRD-L.

## Overview

walter-worker records each coding session in a local SQLite file, the analytics database ([analytics listener](../../analytics-listener/design/analytics-listener-design.md)). `ww knowledge summarize SESSION_ID` asks a language model to summarize one recorded session and stores the answer with it. `ww knowledge analyze` does the same for every session in a time window. When the answer also holds knowledge cards, which are short titled notes about a trap, a practice or a decision, the commands store those too.

These notes are not the summary that the dashboard shows for a session. That one is written by other code when a session ends (design DSGN-K).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| A recorded session can be summarized on request | After `ww knowledge summarize <id>`, the analytics database holds the model's notes for that session |
| The user knows what these commands send | The design lists each request with its content and its bound, and nothing else is sent |

## User Stories

- As a developer, I want short notes on a past session stored next to its record, so that a later session can use them.
- As a developer catching up after a week, I want one command that summarizes every session since a date.
- As a privacy-conscious developer, I want to know which parts of a session these commands send, and to which model, so that I can decide whether to run them.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-M** | `knowledge summarize SESSION_ID` summarizes one recorded session and stores the result for it. It prints which session it summarized and how many knowledge cards it stored. |
| **PRD-N** | `knowledge analyze` summarizes the recorded sessions in a window given as `--since`; the days are those of the machine's own clock. It leaves out sessions that have notes already, unless `--all` asks for them. One session that fails does not stop the others. The command reports how many of the sessions it found were summarized, and names each one it skipped. |
| **PRD-O** | Results are stored only in the local analytics database. A session has at most one set of notes, and summarizing it again replaces them. The notes hold four fields: context to remember, an efficiency tip, memory keywords, and an efficiency score. |
| **PRD-P** | A knowledge card is stored with its type, title, summary, evidence, session and project, and it is not stored twice for the same session. A card comes from one session and is linked to it. |
| **PRD-Q** | The commands send session content only in the requests the design names, and each request has a stated upper bound that still leaves room for the instruction to the model. Which model may be asked, and what is taken out first, follows PRD-K and PRD-L. |
| **PRD-R** | The commands never run from a session's hooks, so they cannot block or slow a session. |
| **PRD-S** | Each failure ends with a message that names its cause and with a non-zero exit status: an unknown session id, a `--since` value that is not understood, no model that may be asked, and a batch in which no session could be summarized. The first three send nothing. |
| **PRD-AA** | Writing the notes of a session again leaves the summary that the dashboard shows as it was. |

`skills/knowledge/SKILL.md`, the text a user of the skill reads, promises the same as PRD-O and PRD-P. PRD-R applies PRD-G of the [parent PRD](../../walter-worker/prd/walter-worker-prd.md), and PRD-Q applies PRD-H there.

## Out of Scope

- The summary shown on a session's page: [analytics-dashboard DSGN-G](../../ui/features/web-dashboard/design/web-dashboard-design-session-page.md).
- Rules made from recurring failures and an estimate of the return on investment, which the older knowledge skill PRD (`docs/features/walter-worker/prd/2026-06-11-knowledge-skill-prd.md` at `07fe388`) also asked for. No code for them exists.

## Resources Needed

A model that may be asked, as in the [entry file](memory-platform-prd.md#resources-needed), and an analytics database with recorded sessions.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created from the backfilled session-knowledge PRD (PRD-A to PRD-G there), checked against the code at `07fe388` |
| 0.2 | 2026-12-26 | Links to deleted documents name their path and commit instead (walter-worker ARD-L) |
| 0.3 | 2026-12-26 | PRD-AA added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.4 | 2026-12-26 | PRD-N: days of the machine's clock, sessions with notes are left out. PRD-O and PRD-P promise what is written: four fields, and a card from one session (QUES-T, QUES-U, QUES-Y, QUES-Z) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
