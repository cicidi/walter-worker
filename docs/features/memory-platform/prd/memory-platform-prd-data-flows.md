---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Where Data Is Stored and Where It Is Sent (PRD)

This page is a part of the [memory-platform PRD](memory-platform-prd.md). It adds the requirements PRD-Q to PRD-S: the vector store can be shared by several processes, every transfer of content to an outside service is listed, and a read that is not a recall does not count as a use. How the code meets them today is in the [data-flows design part](../design/memory-platform-design-data-flows.md). The requirements were written on 2026-12-12 from behaviour that shipped in walter-worker PRs #28, #29, #37, #41 and #53, and were checked against the code at commit `aee499f`.

## Overview

The vector store is a Qdrant database that the mem0 library uses. By default Qdrant runs inside whichever process opens it and locks its folder to that one process. The dashboard, the session-end capture, the curator and the memory MCP servers all open it, so the second one failed, and the failure was turned into an empty result: PR #28 reports a dashboard that showed 0 experiences and memories that could go unsaved.

The parent walter-worker PRD-H requires that session content leaves the machine only where a sub-feature documents it. Two merged changes moved what leaves: capture no longer sends each lesson to a model a second time (PR #37), and the vector store may now be a server at an address the user sets (PR #28). The list of what is sent must follow the code.

A lesson's use count decides how long it stays active. Reads made by the system itself, such as counting lessons for a page, were raising it.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Several processes can use the vector store at the same time | With a Qdrant server configured, a capture that runs while the dashboard is open saves its lessons |
| Switching to a server loses nothing | After the copy, the server holds at least as many lessons as the folder did, with the same vectors |
| The user knows what leaves the machine | Every outside service that receives content from the memory code is named in the design, with what is sent and when |
| Use counts mean recall | A lesson's use count rises only when a person or an agent searched for it |

## User Stories

As a developer who keeps the dashboard open, I want the session-end capture to save its lessons anyway, so that an open page does not cost me a session's memory.

As a privacy-conscious developer, I want one table that says which content goes to which service, so that I can decide which keys and settings to use.

As a developer, I want lessons nobody searches for to go stale, so that the store stays relevant.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-Q | When `COWORKER_QDRANT_URL` is set, every memory command uses the Qdrant server at that address and not the local folder. When it is not set, behaviour is unchanged. Existing lessons can be copied from the folder to the server without computing their embeddings again, and the copy can be repeated safely. Removing the setting returns to the folder. |
| PRD-R | The design lists every place where the memory code, or a session it feeds, sends content to an outside service: what is sent, to which service, and when. It also lists where each kind of memory data is stored. Nothing else is sent. This is how the feature meets the parent walter-worker PRD-H. |
| PRD-S | A read of the vector store that is not a recall by a person or an agent does not change a lesson's use count or last-used time. This covers the duplicate check in capture, picking notes for a feature, the curator's listing, and the dashboard's listing. |

## Out of Scope

Installing or starting a Qdrant server is a manual step described in `setup/qdrant/README.md`; the installer does not do it. Checking that the server address is on this machine, and protecting the server with a key, are not required here and are open question QUES-T in the [design](../design/memory-platform-design-open-questions.md). Reading keys from `~/.coworker/.env` and deleting stored memories stay with PRD-H of the entry PRD. What the dashboard itself sends is specified by the dashboard.

## Resources Needed

For server mode: a Qdrant server binary whose version is within one minor version of the installed `qdrant-client`, as the setup guide says, and on Linux a systemd user service. The script `scripts/migrate_mem0_to_qdrant_server.py`. Tests are `tests/python/test_mem0_qdrant_url.py`, `tests/python/test_migrate_mem0_to_qdrant_server.py`, `tests/python/test_evolution_mem0_reads.py`, `tests/python/test_capture.py` and `tests/python/test_inject.py`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-Q, PRD-R and PRD-S, backfilled from PRs #28, #29, #37, #41 and #53 at `aee499f` |
