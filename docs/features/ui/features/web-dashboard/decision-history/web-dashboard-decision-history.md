---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Web Dashboard — Decision History

Decisions about the site as a whole. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected.

Decisions about one part of the dashboard are in parts of this document: [live sessions](web-dashboard-decision-history-02-live-sessions.md), [live cards](web-dashboard-decision-history-03-live-cards.md), [answers](web-dashboard-decision-history-04-live-answers.md), [session history](web-dashboard-decision-history-05-session-history.md), [search](web-dashboard-decision-history-06-session-search.md) and [usage and graphs](web-dashboard-decision-history-07-usage-graphs.md). ARD-DQ to ARD-DU are in the history of [terminal-dashboard](../../terminal-dashboard/decision-history/terminal-dashboard-decision-history.md). Choices the AI made and the owner has not confirmed are not here; they are open questions in the [design](../design/web-dashboard-design.md#open-questions).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DW | 2026-12-26 | Every figure counts all sessions, also those a script ran. The filter "Only mine" leaves those out. The owner. |
| ARD-DV | 2026-12-26 | The feature analytics-dashboard becomes `web-dashboard`, a sub-feature of `ui`. Its three sub-features become parts of its documents, and the dashboard in the terminal becomes the sub-feature `terminal-dashboard`. Identifiers keep their letters. |
| ARD-DO | 2026-12-26 | The dashboard has three sub-features: live-sessions, session-history and usage-graphs. What belongs to the whole site stays here. Identifiers keep their letters. |
| ARD-DL | 2026-12-25 | The 35 older endpoints under `/api/` that have no caller are removed, with their handlers, their queries, and their tests. The other 14 stay where they are: the page calls 12 of them and tests call 2. |
| ARD-CY | 2026-12-15 | Every spec page and file page has a bar at its top that leads to the home page, to every project's specs, and to the dashboard. The list of projects is made anew each time it opens. |
| ARD-CR | 2026-12-14 | Refreshing the memory snapshot and resetting the circuit breaker get no control on the page. |
| ARD-CL | 2026-12-14 | The left column is drawn as a tree, as in a file manager: groups are folders, and their pages hang below them. |
| ARD-CI | 2026-12-13 | The fixes of the review of 2026-12-13 are applied to the spec in one pass, larger than the limit for a single edit. |
| ARD-CH | 2026-12-13 | Every function of every page has an automated test in a real browser. A change of the code or a decision changes the design, the implementation plan, and the test plan in the same delivery. |
| ARD-CG | 2026-12-13 | The site keeps the colors of Benjamin Blue and takes the layout of CodeBurn: a grouped left column and panels. Running sessions and past sessions are two pages. |
| ARD-CF | 2026-12-12 | The site has a home page with two entries, the specs and the dashboard, and every page leads back up. |
| ARD-N | 2026-11-26 | The dashboard can ask for one password, and it refuses to listen beyond the loopback address without one. Recorded on 2026-12-13. |
| ARD-E | 2026-11-24 | The review-fix pass for this backfill is applied as edits larger than the 10-line/200-character limit, authorized by the owner's 2026-11-24 instruction to decide the approach ("你自己看着弄"). |
| ARD-D | 2026-11-24 | Where the code does not meet a requirement, the PRD keeps the requirement, the design states what the code does today, and the gap is a design Open Question for the owner to decide. |
| ARD-A | 2026-11-24 | The uncommitted 2026-11-04 drafts are rewritten whole in their first commit. Their IDs were never published, so no old-to-new table is kept. |
| ARD-C | 2026-09-25 | Every write request must carry the header `X-Coworker-Dashboard: 1`; requests without it are refused with 403. |
| ARD-F | 2026-09-25 | The server binds to `127.0.0.1` by default, offers a `--host` option to bind elsewhere, and prints a warning when bound to a host other than `127.0.0.1` or `::1`. Before this decision the server bound to every interface (`0.0.0.0`) while announcing itself as localhost. This restates ARD-B with the correct date and commit. |
| ~~ARD-B~~ | ~~2026-07-26~~ | ~~The server binds to `127.0.0.1` by default and warns when told to bind elsewhere.~~ Superseded by [ARD-F](#ard-f). |

## Evidence Appendix

### ARD-DW

The owner, 2026-12-26: "sessions that a script started should be in the statistics", and they are written to the memory too (memory-platform PRD-Z). Since 2026-12-14 the figures had left them out (QUES-CI), because 36 of the 39 sessions of that day were tests.

Rejected: leaving them out as before; the user's own work is still one click away.

### ARD-DV

The owner asked on 2026-12-26 for one feature of what the user sees, with the web dashboard and the terminal dashboard as two of its three sub-features ([ui ARD-A](../../../decision-history/ui-decision-history.md)). With two levels, the former sub-features have no level left, so they became parts, and the owner agreed.

Rejected: a third level; changing the name `analytics-dashboard` in the comments of the code, which would touch some 30 files that other sessions work on and change nothing else.

### ARD-DO

**后来的修改。** ARD-DV (2026-12-26): the three sub-features are parts of the documents now. What this decision says about identifiers and about where a clause stands still holds.

The owner asked on 2026-12-26 for specifications in the order of a book, with at most three sub-features below a feature and no third level, and approved this split. The dashboard had 31 documents in one folder, and the documents on live sessions also held the site's left column, the knowledge graph and the tests of every page.

A clause, a requirement, a task, a test and a decision are kept with the sub-feature whose page they are about. Code, tests and other specifications name the identifiers, so none is changed; the [design](../design/web-dashboard-design.md#dsgn-dw) says where each one is. The part on the API cleanup held one decision and one task, and both are now in the entry documents.

Rejected: one sub-feature for each former part, which makes six; new identifiers for each sub-feature, which would break the names used in the code. Evidence: the owner's instructions of 2026-12-26; walter-worker [ARD-M](../../../../walter-worker/decision-history/walter-worker-decision-history.md#ard-m).

### ARD-DL

The server had two families of endpoints. Today's page reads the 26 under `/api/v2/` and calls all of them. Of the 49 older ones directly under `/api/` it calls 12. Two more are called by tests only and stay (see below). The other 35 had no caller: not the page, not a command, not a hook, and not a skill. Only their own tests called them. They still had to be listed in the design, kept correct, and swept by the tests, so they cost work and gave nothing.

The 35 removed endpoints, all `GET` unless marked:

| Group | Endpoints |
|---|---|
| Totals and lists | `/api/overview`, `/api/sessions` (the list only), `/api/activity`, `/api/daily-sessions`, `/api/projects`, `/api/features` |
| Tools | `/api/tools`, `/api/tool-detail`, `/api/tool-sessions` |
| Files | `/api/files`, `/api/top-files`, `/api/file-stats`, `/api/file-summary`, `/api/file-detail`, `/api/hotspots` |
| Skills | `/api/skills`, `/api/skill-detail`, `/api/skill-timeline`, `/api/skill-sessions`, `/api/skill-session-ids`, `/api/skill-mentions` |
| Knowledge | `/api/knowledge`, `/api/knowledge/{id}/sessions` |
| Cost and models | `/api/cost-analytics`, `/api/models`, `/api/model-usage`, `/api/efficiency` |
| Health and errors | `/api/errors`, `/api/session-errors`, `/api/data-quality`, `/api/memory-stats` |
| Evolution | `/api/evolution/experiences`, `/api/evolution/experiences/{id}` |
| Memory writes | `POST /api/memory/refresh-snapshot`, `POST /api/memory/reset-circuit` |

The module `queries_analytics.py` goes with them, because nothing else called it. Nine of its functions were copies that no endpoint reached even before this change.

Two of the 14 that stay, `/api/sessions/{id}` and `/api/sessions/{id}/messages`, are called by tests only. The owner's list kept them, so they stay.

One consequence is recorded here. The memory snapshot can still be refreshed with `coworker memory refresh`. No command resets the circuit breaker: its endpoint was the only way in, and the breaker now clears only when its 24-hour window ends. PRD-D and the memory-platform design said otherwise and are changed to say this. The function `reset_circuit_breaker` stays in `src/coworker/memory/safety.py` with its test, so a command can call it later; nothing calls it now.

Rejected: keeping `POST /api/memory/reset-circuit` alone, or adding a command for it in this change. Nobody called the endpoint, and ARD-CR already relies on the 24-hour window.

Rejected: moving the 14 older endpoints that stay under one prefix now. That is a rename of working endpoints with little gain, and the page and its tests would change for it.

Evidence: the owner's message of 2026-12-25 in session `dcaf382f`, which says that endpoints without use can be deleted. The counts were taken from the routes of `src/coworker/dashboard/app.py` at `f4fde25` and from the calls in `src/coworker/dashboard/static/`: 49 older endpoints, 12 called by the page, 2 by tests only, 35 by nothing but their own tests; 26 under `/api/v2/`, all called.

The older documents `walter-worker/spec/ai-coworker-spec.md` and the dashboard documents under `self-evolving-agent/` still listed some of these endpoints. They were design history and were deleted on 2026-12-25; their last version is at `07fe388`. DSGN-C of this feature's design is the authority for the interface.

### ARD-CY

The owner found no way from an SDD page back to the home page, and a spec home that showed one project only. On 8099 the way back was a small pill in the lower right corner of a checkout's pages; the 35 file pages opened from the tiles had none; and the list at `/specs/` was written by hand on 2026-12-13, so its walter-worker card led nowhere.

Rejected: a bigger pill in the same corner (the owner chose the top); changing the SDD builder in the-super-lab, which serves other sites too. Evidence: the owner's answers of 2026-12-15 in session 6aa508bf; tracker ticket cicidi/agent-job-tracker#75.

### ARD-CR

The owner did not know what these two controls were for until that was explained. The page has had neither of them since it was rebuilt, the snapshot can be refreshed from the command line, and the breaker counts anew after 24 hours (`memory/safety.py`).

Rejected: two buttons on the Memory page. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; the entry design, DSGN-D.

### ARD-CL

The name of a group was smaller and paler than its pages, and both began at the same place, so the owner could not see the levels. The owner asked for sizes, backgrounds, and indents that show a tree. This adds to ARD-CG.

Rejected: folding groups; eleven pages fit into the window, and folding would hide some. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CN.

### ARD-CI

The owner asked for the review of this spec and for its commit in one instruction. The review found 21 points in ten files.

Rejected: edits of ten lines each, which would leave the files contradicting each other in between. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; `raw/review/2026-12-13-spec-review-live-sessions-gaps.md`.

### ARD-CH

The owner saw a figure that could not be right, "165 mo", which was the count 16 standing without a gap beside "5 mo ago". No test could have found it, because none opened a page. The owner asked that every function be tested, so that a change never again breaks the data a page shows, and that the test plan be part of what is delivered.

Rejected: tests that search the source text of the page, which pass when the page is broken; checks by hand only. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CP; TST-CT to TST-DL.

### ARD-CG

The owner liked CodeBurn's screenshots, asked for its black background, looked at the result the same day, and went back to the colors of the Benjamin theme. The groups of the left column and the split into two pages stayed.

Rejected: CodeBurn's black background and grey panels, tried on 2026-12-13 and not merged. Evidence: the owner's three instructions of 2026-12-13 in session `7e0f5b0a`; DSGN-CN; https://github.com/getagentseal/codeburn (screenshots read 2026-12-13).

### ARD-CF

The owner does not remember the paths of the pages and wants to move between them by links.

Rejected: nothing was weighed against it. Evidence: the owner's instruction of 2026-12-12 in session `7e0f5b0a`; DSGN-CA.

### ARD-N

The dashboard runs all the time and is opened from other machines of the owner's network, and it shows full prompts. ARD-C had left a login out because only the same machine could reach the page. The change was made without a record in this log; the review of 2026-12-13 found the spec still saying that there is no login.

Rejected: UNKNOWN, since nothing was written down at the time. Evidence: walter-worker commit `7e545bf`; `BasicAuthMiddleware` in `src/coworker/dashboard/app.py` and `analytics_dashboard` in `src/coworker/cli_analytics.py` at `ac18924`.

### ARD-E

The 2026-11-24 review of this spec (`raw/review/2026-11-24-spec-review-analytics-dashboard-gaps.md`) found fifteen findings rated 3 or higher. Applying them under the 10-line/200-character edit limit would take many dozens of small edits across five documents. The owner told the AI to decide the approach ("你自己看着弄"). Rejected: splitting the pass into edits under the limit, which would leave the documents inconsistent between edits. Evidence: the owner's instruction of 2026-11-24; the review report above.

### ARD-D

The 2026-11-24 fact pass found five gaps between the requirements and the code (QUES-A to QUES-E). The spec standard's conflict rule is to report and ask, never to pick a side silently. Rejected: lowering the requirements to match the code. Evidence: the design's Open Questions, each citing the code at `a0f4ce0`.

### ARD-A

The drafts named Flask instead of FastAPI, called the dashboard read-only although it has five write endpoints, and described a trace waterfall, session replay, diff view, and heatmap that do not exist. Rejected: correcting them in many small edits. Evidence: the drafts in the shared checkout at `docs/features/walter-worker/features/analytics-dashboard/`; `src/coworker/dashboard/app.py` at `a0f4ce0`.

### ARD-C

The write endpoints approve and reject skills, rewrite `~/CLAUDE.local.md`, and reset the circuit breaker. A plain cross-site form post needs no browser permission check, so any page the user visited could reach them on localhost. A custom header forces that check, which this server does not answer. Rejected: a login, which the loopback-only default does not otherwise need. Evidence: walter-worker commit `3834ee8`; the docstring of `require_dashboard_header` at `a0f4ce0`.

**后来的修改。** ARD-N added a login for the case beyond loopback. The header is still required.

### ARD-F

ARD-B gave the wrong date and commit. Commit `af4cb48` (2026-07-26) only moved a hard-coded `127.0.0.1` while splitting `cli.py` into modules; it added no option and no warning. Commit `b9f9e85` (2026-09-25), titled "the dashboard listened on every interface and said it was localhost", added the `--host` option with the `127.0.0.1` default and the warning, after a period in which the server bound to `0.0.0.0`. The reason is unchanged from ARD-B: the database holds full prompts and tool inputs, and binding to every interface exposes them to the local network. Rejected: binding to all interfaces by default for convenience on remote machines. Evidence: walter-worker commit `b9f9e85`; `git log -S'0.0.0.0' -- src/coworker/cli_analytics.py`; `tests/python/test_cli.py` `test_the_default_host_is_loopback`; the review at `raw/review/2026-11-24-spec-review-analytics-dashboard-gaps.md` (W1).

### ARD-B

Superseded by ARD-F, which corrects the date and the commit. The database holds full prompts and tool inputs. Binding to every interface would expose them to the local network. Rejected: binding to all interfaces by default for convenience on remote machines. Evidence: walter-worker commit `af4cb48`; `tests/python/test_cli.py` `test_the_default_host_is_loopback`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Created with ARD-A to ARD-D |
| 0.2 | 2026-11-24 | Review fixes: added ARD-E (edit-size authorization) and ARD-F, which supersedes ARD-B with the correct date and commit `b9f9e85` |
| 0.3 | 2026-12-12 | Added ARD-G to ARD-M for the Sessions page additions |
| 0.4 | 2026-12-13 | Linked the part on live sessions |
| 0.5 | 2026-12-13 | Added ARD-N, a decision of 2026-11-26 that had no record |
| 0.6 | 2026-12-14 | ARD-M points to ARD-CP |
| 0.7 | 2026-12-15 | Part 04 on live cards is linked |
| 0.8 | 2026-12-15 | ARD-CY to ARD-DA join part 04: the way back on spec pages, the tmux label, the side panel |
| 0.9 | 2026-12-16 | Part 05 on live answers is linked |
| 0.10 | 2026-12-25 | ARD-I: OpenCode sessions have a command too |
| 0.11 | 2026-12-25 | Part 06 on session search is linked |
| 0.12 | 2026-12-25 | Part 07 on the API cleanup is linked |
| 0.13 | 2026-12-25 | ARD-DM is in part 05 |
| 0.14 | 2026-12-25 | ARD-DN is in part 06 |
| 0.15 | 2026-12-26 | ARD-DO: three sub-features. Their decisions moved there; ARD-CF, ARD-CG, ARD-CH, ARD-CI, ARD-CL, ARD-CR and ARD-CY came from the parts on live sessions and live cards, and ARD-DL from the part on the API cleanup, which is gone |
| 0.16 | 2026-12-26 | Part 02 on the terminal is linked |
| 0.17 | 2026-12-26 | Moved from `docs/features/analytics-dashboard/`; the former sub-features are parts, and the terminal is a sub-feature of `ui` (ARD-DV) |
| 0.18 | 2026-12-26 | ARD-DW added |
| 0.18.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
