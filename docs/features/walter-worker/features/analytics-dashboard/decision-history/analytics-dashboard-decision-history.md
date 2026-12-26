---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Dashboard — Decision History

Decisions about the dashboard. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected.

ARD-CA to ARD-CS are in the part [live sessions](analytics-dashboard-decision-history-03-live-sessions.md). ARD-CT to ARD-DA are in the part [live cards](analytics-dashboard-decision-history-04-live-cards.md). ARD-DB to ARD-DH and ARD-DM are in the part [live answers](analytics-dashboard-decision-history-05-live-answers.md). ARD-DI to ARD-DK, ARD-DN, and ARD-DP are in the part [session search](analytics-dashboard-decision-history-06-session-search.md). ARD-DL is in the part [API cleanup](analytics-dashboard-decision-history-07-api-cleanup.md). ARD-DQ is in the part [terminal](analytics-dashboard-decision-history-09-terminal.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-M | 2026-12-12 | A summary also offers any method in the session worth keeping as a skill, as a question the user can accept or ignore. |
| ARD-L | 2026-12-12 | The outcome summary is one paragraph of 100 to 200 characters. |
| ARD-K | 2026-12-12 | A summary is made from every user prompt and the first sentence of every assistant reply. The 12,000-character cut no longer applies. |
| ARD-J | 2026-12-12 | Each session shows a live state: working, waiting, or idle. |
| ARD-I | 2026-12-12 | Resuming is offered as a command to copy, at first for Claude Code sessions only. The page does not run it. |
| ARD-H | 2026-12-12 | A session's summary says what was done and finished. A Regenerate button calls DeepSeek again and overwrites the stored summary. |
| ARD-G | 2026-12-12 | The Sessions page shows every field the Claude Code status line shows for a session. |
| ARD-N | 2026-11-26 | The dashboard can ask for one password, and it refuses to listen beyond the loopback address without one. Recorded on 2026-12-13. |
| ARD-E | 2026-11-24 | The review-fix pass for this backfill is applied as edits larger than the 10-line/200-character limit, authorized by the owner's 2026-11-24 instruction to decide the approach ("你自己看着弄"). |
| ARD-D | 2026-11-24 | Where the code does not meet a requirement, the PRD keeps the requirement, the design states what the code does today, and the gap is a design Open Question for the owner to decide. |
| ARD-A | 2026-11-24 | The uncommitted 2026-11-04 drafts are rewritten whole in their first commit. Their IDs were never published, so no old-to-new table is kept. |
| ARD-C | 2026-09-25 | Every write request must carry the header `X-Coworker-Dashboard: 1`; requests without it are refused with 403. |
| ARD-F | 2026-09-25 | The server binds to `127.0.0.1` by default, offers a `--host` option to bind elsewhere, and prints a warning when bound to a host other than `127.0.0.1` or `::1`. Before this decision the server bound to every interface (`0.0.0.0`) while announcing itself as localhost. This restates ARD-B with the correct date and commit. |
| ~~ARD-B~~ | ~~2026-07-26~~ | ~~The server binds to `127.0.0.1` by default and warns when told to bind elsewhere.~~ Superseded by [ARD-F](#ard-f). |

## Evidence Appendix

### ARD-M

A short overview leaves out reusable methods. The owner wants the summary to point them out and ask whether to keep each one, so that nothing of value is lost.

Rejected: turning every such method into a skill without asking. Evidence: the owner's instruction in session `b433a4a3`; DSGN-L.

**后来的修改。** ARD-CP says what accepting an offer does, which was still open then.

### ARD-L

The owner wants an overview short enough to read at a glance in a list of sessions, and gave the length as 100 to 200 Chinese characters.

Rejected: a summary in five separate parts with a headline, which the first draft of DSGN-G proposed. Evidence: the owner's instruction in session `b433a4a3`; DSGN-G.

### ARD-K

The cut was a guard against a provider rejecting long prompts (commit `9ad28ac`), and 194 of 472 recorded sessions exceed it. Prompts and first sentences span a whole session and stay small.

Rejected: the first 12,000 characters only; and the whole session, which the owner asked for first and withdrew as too slow. Evidence: the owner's instructions in session `b433a4a3`; DSGN-G.

### ARD-J

The owner runs many sessions in tmux and wants to see on one page which are working, which wait for input, and which are idle.

Rejected: reading the state from `closed_at`, which is written at the end of every turn. Evidence: the owner's instruction in session `b433a4a3`; DSGN-J.

**后来的修改。** ARD-CC added a fourth state, ready.

### ARD-I

The owner wants to copy one command that changes folder and resumes a session. The dashboard can be reached from other machines, so the page must not run commands.

**后来的修改。** Since 2026-12-14 OpenCode sessions have a command too. They were left out only because their command was unknown (DSGN-I).

Rejected: a button that runs the command on the machine. Evidence: the owner's instruction in session `b433a4a3`; DSGN-I.

### ARD-H

The existing summary scores efficiency but does not say what a session achieved. The owner wants that, and wants to replace a summary that is missing or poor.

Rejected: keeping earlier summaries as versions; the owner chose to overwrite. Evidence: the owner's instruction in session `b433a4a3`; DSGN-G and DSGN-H.

### ARD-G

The owner watches these fields in the terminal and wants the same ones on the page, so that a session reads the same in both places.

Rejected: showing only what the database records, which lacks the tmux session name, effort level, and context use, among others. Evidence: the owner's instruction in session `b433a4a3`; DSGN-F.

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
| 0.15 | 2026-12-26 | ARD-DP is in part 06; part 09 on the terminal is linked |
