---
feature: session-knowledge
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Session Knowledge — PRD

## Overview

walter-worker records each AI coding session into a local SQLite database, the analytics database (see the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md)). Session knowledge is the pair of commands that turn those records into something shorter. `coworker knowledge summarize SESSION_ID` asks a language model to summarize one recorded session and stores the answer as that session's summary. `coworker knowledge analyze` does the same for every session in a time window. When the model's answer also contains knowledge cards (short titled notes about a trap, a practice, or a decision), the commands store those too. The dashboard and `coworker status` read what is stored.

The [memory platform](../../../../memory-platform/prd/memory-platform-prd.md) already states the one-line requirement for these commands, as its PRD-G, and its design gives a one-paragraph description in clause DSGN-G. This feature is the detailed specification under that requirement: exactly what is read, what is sent to which outside service, what is stored where, and how each command fails. It also has to meet two rules of the [parent PRD](../../../prd/walter-worker-prd.md): PRD-G there, that no component blocks a session through its own failure, and PRD-H there, that session content leaves the machine only where a specification documents it.

One name needs care. walter-worker's code and commit messages also call the work that runs automatically when a session ends "the session summary". That work is memory capture, which belongs to the memory platform and writes nothing this feature stores. The [design](../design/session-knowledge-design.md) separates the two in its first clause.

This document states what the feature must do. The design states how it behaves today, including where the code does not meet a requirement. Facts were checked against the code at commit `aee499f`. Terms are in the [parent glossary](../../../design/walter-worker-design.md#glossary) and in the design's Terms table.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A recorded session can be summarized on request | After `coworker knowledge summarize <id>` succeeds, the analytics database holds one summary row for that session with the model's answer in it |
| A batch survives one bad session | `coworker knowledge analyze` over a window reports how many sessions it summarized and which it skipped, and stops for none of them |
| The user knows what leaves the machine | The design lists every request these commands send: the destination, the model, and the content. Nothing else is sent |
| Sessions are never slowed | No hook runs these commands; they run only when a person or a skill runs them |

## User Stories

As a developer, I want a short summary of a past session stored next to its record, so that the dashboard and the status command can show what the session was about.

As a developer catching up after a week, I want one command that summarizes every session since a date, so that I do not run it once per session.

As a privacy-conscious developer, I want to know exactly which parts of a session are sent to which provider when I run these commands, so that I can decide whether to run them on a given project.

As a developer without an API key, I want the commands to say that no provider is configured and send nothing, so that a missing key never looks like an empty result.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | `knowledge summarize SESSION_ID` reads one recorded session from the analytics database, asks a language model to summarize it, and stores the summary for that session. It prints which session it summarized and how many knowledge cards it stored. |
| **PRD-B** | `knowledge analyze` summarizes every recorded session in a window given as `--since` or `--all`. One session that fails does not stop the others; the command reports the number summarized out of the number found and names each session it skipped. |
| **PRD-C** | The results are stored only in the local analytics database. A session has at most one summary, and summarizing it again replaces that summary. The summary carries what the shipped `knowledge` skill promises: reusable workflows, context to remember, effective operations, pitfalls and fixes, wasted actions, bottlenecks, an efficiency tip, and memory keywords. |
| **PRD-D** | A knowledge card is stored with its type, title, summary, evidence, session, and project. A card is not stored twice for the same session. Cards are produced only for a pattern that recurs across two or more sessions, as the `knowledge` skill states. |
| **PRD-E** | Session content leaves the machine only in the requests the design documents, each with its destination, its model, and a stated upper bound on its size. With no provider key set, nothing is sent. |
| **PRD-F** | The commands never run inside a session's hooks, so their failure or slowness cannot block or slow a session. |
| **PRD-G** | Each failure ends with a message that names its cause and with a non-zero exit status: an unknown session id, an unrecognized `--since` value, no configured provider, and a batch in which no session could be summarized. An unknown session id and an unrecognized `--since` value send nothing. |

PRD-A and PRD-B restate the memory platform's PRD-G in full. PRD-C and PRD-D take their field lists from `skills/knowledge/SKILL.md` at `aee499f`, which is the text a user of the skill reads. PRD-E and PRD-F apply the parent's PRD-H and PRD-G. PRD-G follows commit `9ad28ac`, which added the commands and states that both error paths exit non-zero.

## Out of Scope

Recording sessions and the layout of the analytics database: the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md). Showing summaries and cards: the [analytics dashboard](../../analytics-dashboard/prd/analytics-dashboard-prd.md) and `coworker status` in the [core CLI](../../core-cli/prd/core-cli-prd.md). The automatic work at the end of a session (memory capture, lessons, the knowledge graph): the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md). The language-model client's retry and time limits, which the memory platform design states in its clause DSGN-A. The older product document for this area, the [knowledge skill PRD of 2026-06-11](../../../prd/2026-06-11-knowledge-skill-prd.md), also asks for self-healing rules generated from recurring failures and for a return-on-investment estimate; no code for those exists at `aee499f`, and they are not requirements here.

## Resources Needed

Python 3.11 or later with the `openai` package, which the `test` and `memory` extras in `pyproject.toml` install. A DeepSeek API key in the environment variable `DEEPSEEK_API_KEY`, or a Gemini key in `GEMINI_API_KEY`. An analytics database with recorded sessions. Tests are in `tests/python/test_knowledge.py` and `tests/python/test_cli.py`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f` (ARD-D) |
