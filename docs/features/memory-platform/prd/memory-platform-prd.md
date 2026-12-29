---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Memory Platform — PRD

## Overview

The memory platform lets walter-worker remember across sessions. At the end of each Claude Code session, it asks a language model to extract lessons and candidate skills from the transcript. Lessons go into a local vector store, a database that finds text by meaning rather than by exact words. Facts about code, documents, and decisions go into a local knowledge graph at `~/.ww/memory/graph.json`. Later sessions query both, and a weekly curator ages old memories. A snapshot of the project's memories can be written into `~/CLAUDE.local.md`, so the next session starts with them. A related command group, `ww knowledge`, summarizes recorded sessions into the analytics database. Capture runs once per session, from a detached SessionEnd hook (design DSGN-A, ARD-H).

This feature implements PRD-E of the [parent walter-worker PRD](../../walter-worker/prd/walter-worker-prd.md), and it must meet the parent's PRD-G (no component blocks a session through its own failure) and PRD-H (session content leaves the machine only where documented). Terms are defined in the [parent glossary](../../walter-worker/design/walter-worker-design.md#glossary).

This document states what the memory platform must do. The [design](../design/memory-platform-design.md) states how it behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`, and capture's trigger at `634adf1`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Sessions leave memories | After a session ends on a configured machine, its lessons can be found with `ww memory search` |
| Memory never gets in the way | A missing key, a missing library, or a bad dump never stops a session or blocks later captures |
| The user knows what leaves the machine | Every place session content is sent to an outside service is documented, and nothing else is sent |
| Calls to a cloud model through an API can be switched off, and known forms of secrets are removed first | With `llm.provider` set to `off` the model client asks no model but Claude, whatever else is set; in every case, a key of a known form in a session's text is not in what the client sends |

## User Stories

As a developer, I want lessons from past sessions captured without my effort, so that the agent stops repeating mistakes I already corrected.

As a developer starting a session, I want the project's key memories in front of the agent, so that I do not re-explain conventions every time.

As a developer, I want old and unused memories to fade on their own, so that the store stays relevant.

As a privacy-conscious developer, I want to know which content goes to which provider, and to be able to delete what was stored.

As a privacy-minded user, I switch off the cloud models that walter-worker would ask through an API with one setting, and I know that the usual forms of keys and passwords are taken out of the text walter-worker itself sends to any model, and that a password typed with no label can be missed.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | At session end, the transcript is turned into lessons, candidate skills, and graph facts. Without a configured key, capture does nothing and stays quiet; no failure in capture blocks the session. |
| **PRD-B** | Graph facts are merged into the knowledge graph with duplicates folded together. A dump that cannot be merged is set aside and does not block the dumps after it, and concurrent merges do not lose updates. |
| **PRD-C** | `memory query` searches the graph and the vector store together and returns results within a size budget; `memory search` searches the vector store. |
| **PRD-D** | A curator runs at most weekly: it marks unused memories stale, archives long-stale ones, exports active memories to `MEMORY.md`, expires old pending skills, and removes raw analytics session folders that are already imported and old. |
| **PRD-E** | `memory refresh` writes the current project's memory snapshot and the critical wrong-history rules into `~/CLAUDE.local.md`, changing only the text between its markers. |
| **PRD-F** | Candidate skills are staged for human approval, at most three per day, and never promoted without approval. |
| **PRD-G** | `knowledge summarize` and `knowledge analyze` turn recorded sessions into summaries and knowledge cards in the analytics database. |
| **PRD-H** | Keys are read from the environment only. The user can delete stored memories. |
| **PRD-I** | `memory init` and `memory sync` build or extend the graph from Graphify output (a tool that maps a codebase into a graph); `init` never replaces a populated graph without `--force` and a backup. The code part of the graph is read again every week from a repository named once, and what is gone from the repository is removed from the graph. |
| **PRD-J** | `memory wrong-history record` writes a lesson entry and rebuilds the index; `index` only rebuilds it. |
| **PRD-K** | One setting stops every call to a cloud model through an API and a key, such as DeepSeek, whatever other setting names that model. Claude, asked through the `claude` command on the user's own login, is not stopped: Haiku still writes memory notes, summaries and handoffs, and the auto-worker and `ww memory validate` still run (design QUES-S). |
| **PRD-L** | Before the model client sends text to any language model, known forms of keys and passwords are taken out of it. A secret in a form the patterns do not know can be missed. A file or a command that the text names is sent as text, not opened or run. What Claude Code itself sends, and the auto-worker and `ww memory validate`, are not covered. |
| **PRD-V** | Each fact added to the graph since 2026-12-14 names the sessions it came from. |
| **PRD-W** | `memory query` picks its starting points for facts and for code separately, so that code does not crowd out facts. |
| **PRD-X** | Notes are kept under the name of the repository. A note saved in any of its checkouts is found by that name. |
| **PRD-Y** | `memory search` for a project that has no notes says so. |
| **PRD-Z** | A session that a script ran, or that ran in a temporary folder, adds to the memory like any other. |
| **PRD-AB** | When Haiku fails and no cloud model may stand in, memory notes, also those of `ww memory train`, session summaries and handoffs wait in a local queue. Later sessions retry each up to three times; a model that does not answer counts once a day. |
| **PRD-AC** | The model is asked to describe a candidate skill in the language of the setting `output.language`, or in that of the user's messages when it is empty, and, at the end of a session, to give it a short English name. |
| **PRD-AD** | The model that finds notes by meaning is downloaded in the background. No session waits for it; until it is there, the steps that need it are put off, not lost. |
| **PRD-AE** | Good notes are never replaced by an answer that cannot be read, and a long session is sent with its whole instruction; what is cut is the conversation. |
| **PRD-AF** | A lesson that is stored already is not stored a second time. The stored lesson records the session in which it came up again. |
| **PRD-AG** | When the model's answer at the end of a session is cut off, the lessons that arrived whole are kept. |
| **PRD-AH** | A session of a feature starts with up to five notes about it: only what the user said, dated, with a warning that a note can be out of date. One setting turns this off. |
| **PRD-AI** | Looking at a note does not count as using it: the dashboard, the curator, the check for copies and the pick of notes for a feature leave its use count alone. |
| **PRD-AJ** | `memory search`, `memory query` and the memory MCP server also search the notes that Claude Code keeps by itself, as they are at that moment, and name the file of each. They never change them. |

PRD-M to PRD-S, which say in full what PRD-G asks for, are in the part [the knowledge commands](memory-platform-prd-session-knowledge.md).

## Out of Scope

Recording sessions into the analytics database is the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md). Approving and rejecting staged skills is done through `ww skill`, in the [core CLI](../../core-cli/prd/core-cli-prd.md). The model-backed validation command (`memory validate`) and batch training (`memory train`) are experimental and described only briefly.

## Resources Needed

Python with the `memory` extras: mem0, Qdrant in local mode, and fastembed, each defined in the [parent glossary](../../walter-worker/design/walter-worker-design.md#glossary). The `claude` command, logged in, for capture and the other steps that ask a model; a DeepSeek or Gemini key only when the user allows that cloud model as a fallback (ARD-J). The curator, search, and the snapshot ask no model. Graphify for `init` and `sync`. Tests live under `tests/memory/` and `tests/python/`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0`; the graph pipeline added, the false write-safety and audit claims removed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: the per-turn capture gap noted, parent PRD and glossary linked, long sentences split (ARD-D, ARD-F) |
| 0.4 | 2026-11-24 | Overview: capture runs once per session (ARD-H) |
| 0.5 | 2026-12-14 | PRD-I: the weekly scan |
| 0.6 | 2026-12-25 | PRD-H: keys are read from the environment only, not from `~/.coworker/.env` |
| 0.7 | 2026-12-25 | PRD-K and PRD-L, the model switch and the redaction, moved here from install-and-uninstall (PRD-T, PRD-U) |
| 0.8 | 2026-12-25 | The part on the knowledge commands added, PRD-M to PRD-S; Resources name the `claude` command (ARD-J) |
| 0.9 | 2026-12-26 | PRD-V to PRD-AC added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.10 | 2026-12-26 | PRD-Z turned around by the owner; PRD-AD and PRD-AE added |
| 0.11 | 2026-12-26 | PRD-AF to PRD-AI added from the backfill of 2026-12-12 (cicidi/agent-job-tracker#30) |
| 0.12 | 2026-12-27 | PRD-AB: a model that does not answer counts once a day |
| 0.12.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.13.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.14.0 | 2026-12-27 | PRD-AC: the language is a setting (ARD-Y) |
| 0.15.0 | 2026-12-28 | PRD-AJ: Claude Code's own memory is searched too (ARD-Z) |
| 0.16.0 | 2026-12-28 | PRD-AB: the notes of `ww memory train` wait too |
| 0.17.0 | 2026-12-28 | PRD-L: a file or a command that a text names stays text |
