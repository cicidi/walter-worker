---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Decision History, part 02 (November and December 2026)

This is a part of the [analytics dashboard decision history](analytics-dashboard-decision-history.md). The entry file holds decisions ARD-A to ARD-F. This part holds the decisions that are in effect in the code at commit `aee499f` and were made by the pull requests merged after commit `634adf1`. Newest first. Each decision has an entry in the Evidence Appendix with its reason, the options it rejected, and the evidence.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`. An identifier with one letter, such as ARD-F, refers to the entry file.

The reasons are quoted or paraphrased from commit messages and code comments. Where no message or comment names a rejected option, the entry says UNKNOWN and does not guess one.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-BG | 2026-12-12 | The user sets the column widths of the Sessions table by dragging. The widths are kept in the browser's local storage, and only the Sessions table has this. |
| ARD-BF | 2026-11-26 | Ten wrong passwords from one address within five minutes lock that address out until the five minutes have passed, also for the right password. A request without a login does not count. |
| ARD-BE | 2026-11-26 | The page is rebuilt around findings stated as sentences, with one set of filters for every page. Its data comes from new endpoints under `/api/v2/`; the older endpoints stay unchanged. |
| ARD-BD | 2026-11-26 | The dashboard runs as a systemd user service on loopback port 8099, and the default port of the start command changes from 8080 to 8099. |
| ARD-BC | 2026-11-26 | A password is optional. When it is set, every request needs it, through HTTP Basic Auth. Without a password the dashboard refuses to listen on any address other than loopback. |
| ARD-BB | 2026-11-25 | The dashboard reads the lesson store by listing it and never by searching it. |
| ARD-BA | 2026-11-25 | A figure reports what the database holds: a tool failure is the recorded outcome of the call, a rate is taken over calls with a known outcome, a day is a local calendar day, and a session's duration is its active time. |

## Evidence Appendix

### ARD-BG

Reason: the commit message of `59e3922` (PR #72) states that the Sessions table has ten columns and the automatic layout does not always give each the room a user wants. Only the Sessions page opts in, so the shared table is unchanged on every other page. Rejected: UNKNOWN; the commit names no alternative. A related fix one commit earlier, `0332387` (PR #71), limits the width of a model name, because a model name of 68 characters without a break had made the Model column 381 pixels wide and cut off the Cost column. Evidence: commits `59e3922` and `0332387`; `tests/python/test_dashboard_v2.py` `test_the_sessions_table_has_columns_the_user_can_drag` and `test_a_long_model_id_cannot_widen_the_session_tables`. Design: DSGN-BJ in the [pages part](../design/analytics-dashboard-design-pages.md).

### ARD-BF

Reason: the commit message of `7891f52` (PR #34) states that the dashboard can be public and the password is chosen by the user, with nothing limiting guesses. Requests without a login do not count so that a browser's first request cannot lock anyone out. The right password is refused during the lockout so that someone who guesses cannot tell when a guess was right (comment in `src/coworker/dashboard/app.py`). Rejected: UNKNOWN; the commit names no alternative. Evidence: commit `7891f52`; the four lockout tests in `tests/python/test_dashboard_auth.py`. Design: DSGN-BC in the [service and access part](../design/analytics-dashboard-design-service-and-access.md).

### ARD-BE

Reason: the commit message of `4056147` (PR #31) describes the new layout as pages that open with findings stated as sentences, each backed by tables with rows that open, and one filter bar for agent, model, project, and time range. It states three rules for the new queries: a prompt is a user message a person typed; error rates divide by calls with a known outcome; missing data is returned as empty, not 0. The reason for rebuilding rather than extending the earlier page is UNKNOWN; the commit states none. Rejected: changing the older endpoints; the commit says "Old /api routes are unchanged". Other rejected options: UNKNOWN. Evidence: commit `4056147`; `tests/python/test_dashboard_v2.py`. Consequence recorded as open questions: the page no longer refreshes itself (QUES-BA), and 34 older read endpoints are served without a page that reads them (QUES-BJ). Design: DSGN-BF to DSGN-BM.

### ARD-BD

Reason: the first commit message inside `7e545bf` (PR #30) states that the service runs the dashboard outside any Claude session; the unit file's comment adds that closing a session no longer stops it. The reason for port 8099 instead of 8080 is UNKNOWN; the commit states the change and no reason. PR #34 (commit `7891f52`) added the advice to run the service from its own clone of the `master` branch, because with an editable installation the service runs whatever branch is checked out in the working folder. Rejected: UNKNOWN. The commit message says the service runs "at boot"; the unit is tied to the user's systemd session, and whether that starts at boot depends on a setting the repository does not make (QUES-BE). Evidence: commits `7e545bf` and `7891f52`; `setup/dashboard/coworker-dashboard.service`. Design: DSGN-BA and DSGN-BD.

### ARD-BC

Reason: the second commit message inside `7e545bf` (PR #30) states that with the password set every HTTP and WebSocket request needs the login, that without it nothing changes, and that a start on a non-loopback host now exits with an error where it only printed a warning before. The code comment in `src/coworker/cli_analytics.py` gives the reason for the refusal: the dashboard serves sessions and memories and can change memory state. Rejected: a warning only, which is what the entry file's ARD-F records and what this decision replaces for non-loopback hosts. The entry file's ARD-C lists "a login" as a rejected option for protecting write requests; a login now exists, and the header check of ARD-C is kept beside it. Other rejected options: UNKNOWN; no commit or comment discusses any. Evidence: commit `7e545bf`; `tests/python/test_dashboard_auth.py`. Design: DSGN-BA and DSGN-BB.

### ARD-BB

Reason: the commit message of `125bc0f` (PR #29) states that searching the store raises the use count and the last-used time of every lesson it returns. The Evolution overview counted lessons with a search for 1,000 results, so every page load rewrote 1,000 lessons, took about 16 seconds, capped the count at 1,000 while the store held 2,488, and refreshed the last-used time of lessons the curator was about to expire. Rejected: counting with a search, which is the behaviour the commit removed. The rebuilt page (PR #31) follows the same rule for the Memory page. Evidence: commits `125bc0f` and `4056147`; `tests/python/test_evolution_mem0_reads.py`; `tests/python/test_dashboard_v2.py` `test_browse_filters_and_never_searches`. Consequence: use counts recorded before 2026-11-25 overstate real recall, and the Memory page says so. Design: DSGN-BI.

### ARD-BA

Reason: the commit message of `d75fd65` (PR #27) lists what the queries had reported wrongly. Active sessions were counted as sessions never closed, which was 644 of 785. Daily charts took the last days that had sessions and grouped by UTC day, so a 14-day chart spanned seven weeks. Model totals were multiplied by each session's number of tool calls. Failures were guessed from the word "error" in a tool's output. A session resumed later had its duration read as 17 days. Rejected: each of those earlier rules. Evidence: commit `d75fd65`; `tests/python/test_dashboard.py` `test_models_sums_are_not_multiplied_by_tool_calls`, `test_errors_use_the_error_flag_not_the_text`, and `test_skill_detail_matches_name_in_args`. The importer side of the same pull request is ARD-G and ARD-H of the [analytics listener decision history](../../analytics-listener/decision-history/analytics-listener-decision-history-02-2026-12.md). Design: DSGN-BG, DSGN-BH, and DSGN-BO.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-BA to ARD-BG from the commits merged between `634adf1` and `aee499f` |
