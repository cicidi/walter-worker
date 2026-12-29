---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Web Dashboard — PRD

## Overview

This is a sub-feature of [ui](../../../prd/ui-prd.md). It was the feature `analytics-dashboard` until 2026-12-26 (ARD-DV). The web dashboard is a local web page, started with `ww analytics dashboard`, that shows what the [analytics listener](../../../../analytics-listener/prd/analytics-listener-prd.md) recorded: sessions, the tools and files they used, skills, knowledge cards (entries that `ww knowledge` derives from recorded sessions and stores in the analytics database), features, costs, errors, and the memory graph. It must also let the user act on a few things from the page, such as approving a skill that the memory loop proposed. The memory loop is the part of the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md) that extracts candidate skills from finished sessions and stages them for review. The dashboard reads the local analytics database and a few other local stores. By default it must be reachable only from the machine it runs on.

This document states what the dashboard must do. The [design](../design/web-dashboard-design.md) states how it behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`.

This document holds what concerns the whole site; what concerns one part of the site is in a part of this document. Which of them holds a given requirement is in the [design, DSGN-DW](../design/web-dashboard-design.md#dsgn-dw).

| Part | What the user gets |
|---|---|
| [live sessions](web-dashboard-prd-live-sessions.md), [answers](web-dashboard-prd-live-answers.md) | The sessions that run now, their cards, and answers from the page |
| [sessions of OpenCode](web-dashboard-prd-live-opencode.md) | The same for a session of OpenCode; not built yet |
| [session history](web-dashboard-prd-session-history.md), [search](web-dashboard-prd-session-search.md) | Past sessions: one opened session, its summary, the command that resumes it, and the search |
| [usage and graphs](web-dashboard-prd-usage-graphs.md) | How much was done, what was used, and the graphs of projects, skills and knowledge |

The dashboard in the terminal, PRD-EB to PRD-EK, shows the same pages without a browser. It is a sub-feature of its own, [terminal-dashboard](../../terminal-dashboard/prd/terminal-dashboard-prd.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| See recent work at a glance | The summary page shows session totals, active sessions, recent sessions, top tools, and a 14-day activity chart |
| Safe by default | A fresh start listens only on the loopback address (`127.0.0.1`, reachable only from the same machine), and a write request from another site is refused |
| One address | Every page of the site can be reached from the home page by links, and has a link back |

## User Stories

As a developer, I want a dashboard of my recent sessions, so that I can see which projects and tools take my time.

As a developer reviewing skills the memory loop proposed, I want to approve or reject them from the page, so that I do not need the command line for it.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | `ww analytics dashboard` starts the page on a chosen port and host, defaulting to the loopback address, warns when bound elsewhere, and can point at a different database. |
| **PRD-B** | The page shows sessions, the tools, skills, and files they used, projects, rules, memory, the health of the data, insights, and the evolution of skills. The groups are those of PRD-CR. |
| **PRD-C** | Every page reads data through a documented HTTP interface; each read endpoint answers without a server error even when the database is empty or new. |
| **PRD-D** | Actions that change state are accepted only from the dashboard's own page. These actions are approving or rejecting proposed skills, changing a skill's status, switching a rule, writing a session's summary, and accepting an offered method. Refreshing the memory snapshot is left to the command line (ARD-CR). The memory circuit breaker has no reset: it clears when its 24-hour window ends (ARD-DL). |
| **PRD-E** | Every number on the page comes from recorded data; a figure that has no data behind it is shown as missing, not as zero. |
| **PRD-F** | The summary refreshes itself while the page is open. |
| **PRD-CA** | The site has a home page with one entry for the specs and one for the dashboard. Every page has a link that leads back up. |
| **PRD-CQ** | The site keeps the colors of the owner's theme, Benjamin Blue. Its parts stand in panels, and the left column is grouped, in the manner of the CodeBurn desktop app. |
| **PRD-CR** | The left column groups the pages: Overview; Session with Live and Session history; Analysis with Memory, Tools and skills, Files, Projects, Rules, and Data health; Insight with Insights and Evolution; and Spec at the bottom. It is drawn as a tree: size, ground, and indent show which entry is a group and which page belongs to it. |
| **PRD-CT** | Every function of every page has an automated test that uses the page in a real browser and compares what it shows with known data. A change to the code changes the design, the implementation plan, and the test plan in the same delivery. |
| **PRD-FN** | Wherever a total of tokens or cost comes from only some of the sessions, the page says from how many of how many. |
| **PRD-FQ** | Whenever sessions that a script started are left out, the page says how many. The Live board leaves them out and can list them; every other page leaves them out only with "Only mine" (PRD-GA). |
| **PRD-FR** | An address from before a change of the site's paths leads to the new address. |
| **PRD-FS** | The home page of the specs is rebuilt from the projects on the disk each time it is opened. A project that is gone has no link there. |
| **PRD-FT** | Without a password, the server answers only requests made to the machine's own names, so no other website can read the data. |
| **PRD-FU** | Spec pages and the files in them are kept apart from the dashboard: a script in them cannot read its data with the user's login. |
| **PRD-FV** | On every page of the dashboard, recorded text, names and file contents are shown as text and never run. Spec pages are handled separately (PRD-FU). |
| **PRD-FW** | When the data of a page, of the Live page or of a search fails to load, the page says why and offers a button to try again. The Live page keeps its last states and says that they are old; it never takes missing data for "no session runs". |
| **PRD-FX** | When a proposed skill is approved but fails the safety check, the page shows the reason. |
| **PRD-FY** | The Data health page shows the last 30 days next to all time. |
| **PRD-GA** | Every total counts all sessions, including those a script ran. A filter "Only mine" leaves those out, and it applies to all pages with filters (ARD-DW). |
| **PRD-GB** | The switches of walter-worker stand on one page: those of features that cost money, send content out, or interrupt the user, and every switch that exists already. |
| **PRD-GD** | Beyond this machine the dashboard is open only with a password. When one is set, every request needs it, and an address that guesses wrong too often has to wait. When one is set and cannot be read, the dashboard shows nothing but the reason. |

## Out of Scope

Recording and importing sessions is the [analytics listener](../../../../analytics-listener/prd/analytics-listener-prd.md). The memory graph itself and the skill proposal loop belong to the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md). A login with several users is not provided; there is one password (ARD-N).

## Resources Needed

Python with FastAPI and uvicorn; a browser. Tests are pytest suites under `tests/python/` and `tests/analytics/`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0`; the false Flask, read-only, waterfall, replay, and heatmap claims removed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: the Overview states requirements, not current behavior; terms explained; memory platform linked; PRD-G added for viewing one session (ARD-E) |
| 0.4 | 2026-12-12 | Sessions page additions: PRD-H to PRD-M, one goal, and one user story (ARD-G to ARD-M) |
| 0.5 | 2026-12-13 | Linked the part on live sessions |
| 0.6 | 2026-12-13 | PRD-B names the pages of today; the login is in scope (ARD-N) |
| 0.7 | 2026-12-14 | PRD-D, PRD-H, PRD-I, and PRD-M follow the owner's answers (ARD-CN to ARD-CR) |
| 0.8 | 2026-12-15 | The live sessions part holds PRD-CY to PRD-DC |
| 0.9 | 2026-12-16 | The live answers part is linked |
| 0.10 | 2026-12-25 | PRD-K: OpenCode sessions too |
| 0.11 | 2026-12-25 | The session search part is linked |
| 0.12 | 2026-12-25 | PRD-D: the circuit breaker has no reset (ARD-DL) |
| 0.13 | 2026-12-25 | The part on usage by period and two graphs is linked |
| 0.14 | 2026-12-25 | PRD-DY is in the session search part |
| 0.15 | 2026-12-26 | Three sub-features (ARD-DO): PRD-G, PRD-I, PRD-J, PRD-K and PRD-M moved to session-history, PRD-H and PRD-L to live-sessions; PRD-CA, PRD-CQ, PRD-CR and PRD-CT, which concern the whole site, came from the part on live sessions |
| 0.16 | 2026-12-26 | The part on the terminal is linked |
| 0.17 | 2026-12-26 | Moved from `docs/features/analytics-dashboard/`; the former sub-features are parts, and the terminal is a sub-feature of `ui` (ARD-DV) |
| 0.18 | 2026-12-26 | PRD-FN, PRD-FQ to PRD-FY added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.19 | 2026-12-26 | PRD-FN on every page; PRD-FW: the Live page and the search too; PRD-GA and PRD-GB added |
| 0.20 | 2026-12-26 | PRD-GD, the password, added from the backfill of 2026-12-12 (cicidi/agent-job-tracker#30) |
| 0.21 | 2026-12-26 | PRD-FQ and PRD-FY follow PRD-GA: a script's sessions are left out only on the Live board and with "Only mine" |
| 0.21.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.22.0 | 2026-12-28 | PRD-GD: a password that cannot be read closes the dashboard (from IMPL-U of cicidi/walter-worker#302) |
| 0.23.0 | 2026-12-28 | The part on sessions of OpenCode (cicidi/walter-worker#273) |
