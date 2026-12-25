---
feature: analytics-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — PRD: findings and access

This is a part of the [analytics dashboard PRD](analytics-dashboard-prd.md). The entry file holds requirements PRD-A to PRD-G, written from the code at commit `a0f4ce0`. This part holds the requirements that the pull requests merged up to commit `aee499f` added: access from other machines with a password, running as a service, and the rebuilt page that states findings.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`. An identifier with one letter, such as PRD-F, refers to the entry file.

**Not in this part.** The four things tracker ticket 16 adds to the Sessions page (status-line fields for each session, an outcome summary with a Regenerate button, a resume command that can be copied, and a live working, waiting, or idle state) are specified by the session that owns that ticket.

How the code behaves at `aee499f` is in three design parts: [service and access](../design/analytics-dashboard-design-service-and-access.md), [pages](../design/analytics-dashboard-design-pages.md), and [endpoints](../design/analytics-dashboard-design-endpoints.md).

## Overview

The dashboard is a local web page that shows what the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md) recorded about sessions with AI coding tools. Three things changed after the entry file was written.

First, the dashboard can be reached from another machine. That needs a login, because the page shows prompts, file paths, and stored lessons, and has actions that change files on the machine. The entry file's Out of Scope says that access from other machines with a login is not provided; PR #30 provided it.

Second, the dashboard can run all the time as a background service, so it no longer stops when the AI session that started it ends.

Third, the page was rebuilt (PR #31). The earlier page showed tables of everything recorded. The rebuilt page is meant to answer questions about how the user works with AI tools: which tools fail and why, which capabilities go unused, how the user prompts, how long sessions run, what they cost, and whether the memory work pays off. The owner's standing rule for all of it is that a number on the page must be traceable to its source of truth, and that a number being present does not make it correct.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Safe to expose | The dashboard never listens beyond the machine itself without a password, and a run of password guesses is stopped |
| Always available | The dashboard runs without an open AI session and comes back after a failure |
| Findings, not only tables | Each analysis section opens with at least one sentence that states what the data shows |
| Every figure is traceable | For every figure on a page, the design names the table or file it is computed from |
| Missing is not zero | A value that was not recorded is never shown as 0 |

## User Stories

As a developer who works on more than one machine, I want to open the dashboard from another machine with a password, so that I can read it without leaving it open to everyone on the network.

As a developer, I want the dashboard to keep running when I close my AI session, so that the address always works.

As a developer, I want the page to tell me which tool fails most and why, so that I can change a habit instead of reading tables.

As a developer who doubts a number, I want to know which table or file it comes from and how much of the data behind it is recorded, so that I can check it.

As a developer who invested in session memory, I want evidence for each stage of it, so that I can see whether stored lessons are ever used.

As a developer reading the list of sessions, I want to set the column widths myself and keep them, so that long values do not hide the columns I care about.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-BA | `coworker analytics dashboard` listens on the loopback address and port 8099 by default. It refuses to start on any other address unless a password is set. |
| PRD-BB | When a password is set, every request needs the user name and the password. After ten wrong passwords from one address within five minutes, that address is refused, also with the right password, until the five minutes have passed. A request without a login does not count as a wrong password. |
| PRD-BC | The dashboard can run as a background service of the user that does not depend on an AI session, starts with the user's service session, and restarts after a failure. |
| PRD-BD | One set of filters (agent, model, project, time range) applies to every page that shows session data. The filters in effect are part of the page address. |
| PRD-BE | The page states findings as sentences with the figures behind them, for at least: where tools fail and why, which capabilities are used, how the user prompts, the shape of sessions, and tokens, cache, and cost. |
| PRD-BF | Every figure is computed from a named table or file. A value that was not recorded is shown as missing, never as 0, and one page reports for each field how much of it is recorded. |
| PRD-BG | A Memory page gives evidence for each stage of session memory: capture, storage, recall, what is handed to new sessions, and session summaries. The stored lessons can be searched and read there, and reading does not count as a use of a lesson. |
| PRD-BH | The Sessions page lists the sessions that match the filters, can be sorted, and opens a session's detail in place. The user can set each column's width by dragging; the widths are remembered in that browser and can be reset. A long value in one column cannot push another column out of view. |
| PRD-BI | A Rules page lists the standing rules for agents and lets the user switch one rule on or off. |
| PRD-BJ | The page works when opened with the login in its address, and the browser never runs an outdated page file together with a current one. |

## Out of Scope

Recording and importing sessions is the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md). What the memory stages do, and what a lesson is, belongs to the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md); this document asks only that the dashboard shows evidence about them. What a rule is, and which folders receive the rules, belongs to the [standing rules](../../standing-rules/prd/standing-rules-prd.md) feature. An encrypted connection is not provided by the dashboard itself. More than one user, or different rights for different users, is not provided: there is one user name and one password. The four additions of tracker ticket 16 named at the top are out of scope for this part.

## Resources Needed

Python with FastAPI and uvicorn; a current browser that supports JavaScript modules; for the service, a Linux machine with systemd. Tests are pytest suites under `tests/python/`. No browser test tool is part of the test suite at `aee499f`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: PRD-BA to PRD-BJ for PRs #27, #29, #30, #31, #32, #34, #35, #42, #71, and #72 |
