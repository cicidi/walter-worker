---
feature: analytics-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Design: pages

This is a part of the [analytics dashboard design](analytics-dashboard-design.md) (file `analytics-dashboard-design.md`). It describes the ten pages the dashboard has at commit `aee499f`, what each page shows, and where each figure on a page comes from. The page was rebuilt by PR #31 (commit `4056147`) after the entry file was written, so the entry file's section DSGN-B describes pages that no longer exist. This part is the later reading of the code.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`. An identifier with one letter, such as PRD-F, refers to the entry files.

**Not in this part.** Tracker ticket 16 adds four things to the Sessions page: status-line fields for each session, an outcome summary with a Regenerate button, a resume command that can be copied, and a live working, waiting, or idle state. They are specified by the session that owns that ticket and are left out here on purpose. DSGN-BJ describes the Sessions page only as it is at `aee499f`.

The requirements are PRD-BD to PRD-BJ in the [PRD part](../prd/analytics-dashboard-prd-findings-and-access.md). The addresses the pages read are listed in the [endpoints part](analytics-dashboard-design-endpoints.md). Starting the dashboard and the login are in the [service and access part](analytics-dashboard-design-service-and-access.md).

Every statement below was read from the code at commit `aee499f`: the page files in `src/coworker/dashboard/static/` (`index.html`, `app.css`, `graph.html`, and the five modules in `app/`), and the query files `queries_v2.py`, `queries_memory_roi.py`, and `queries_evolution.py` in `src/coworker/dashboard/`. The page was not opened in a browser to write this document, and no test at `aee499f` opens it in a browser either (QUES-BL).

## Terms

| Term | Meaning |
|---|---|
| Source of truth | The table or file a figure is computed from. The owner's standing rule is that every number on a page must be traceable to one. |
| `analytics.db` | The SQLite database `~/.coworker/analytics/analytics.db` that the [analytics listener](../../analytics-listener/design/analytics-listener-design-import.md) fills. Its tables used here are `sessions`, `session_stats`, `messages`, `tool_calls`, `file_ops`, and `session_summaries`. |
| Agent | The AI coding tool a session ran in: `claude-code` or `opencode`. The database column is `sessions.ide`. |
| Prompt | A message the user wrote: a row of `messages` of type `user` that is not empty and does not start with `<`. Text that starts with `<` was inserted by the AI tool, not typed. |
| Known outcome | A tool call whose `tool_calls.is_error` value is 1 (failed) or 0 (succeeded). Older rows have no value there. |
| Failure rate | Failed calls divided by calls with a known outcome. Calls without a known outcome are left out, not counted as successes. |
| Active time | `session_stats.duration_min`: the minutes of a session in which something happened, leaving out every gap longer than 30 minutes. |
| Lesson store | The store of lessons that the [memory platform](../../../../memory-platform/design/memory-platform-design.md) keeps with the mem0 library. |
| Dash | The character `–`, which the page shows where a value was not recorded. |

## DSGN-BF: The page frame, the filters, and how missing values are shown

This section implements PRD-BD and PRD-BJ, and the display half of PRD-BF.

**One page, ten views.** The dashboard is one HTML page. A column on the left lists ten views, which this document calls pages. The page in view is named in the part of the address after `#`, so each page and each filter setting has its own address that can be bookmarked or sent to someone.

| Page | Address | Uses the filters |
|---|---|---|
| Overview | `#/` | yes |
| Insights | `#/insights` | yes |
| Memory | `#/memory` | no |
| Sessions | `#/sessions` | yes |
| Tools and skills | `#/tools` | yes |
| Files | `#/files` | yes |
| Projects | `#/projects` | yes |
| Rules | `#/rules` | no |
| Evolution | `#/evolution` | no |
| Data health | `#/health` | no |

**The filters.** A bar above the page holds four filters: Agent, Model, Project, and a time range of all time, 7 days, 30 days, or 90 days. A filter keeps only the sessions that match, and every figure on a filtered page is then computed from those sessions. The time range compares the session's start time (`sessions.created_at`) with the current time. The choices offered for Agent, Model, and Project, with the number of sessions for each, come from the `sessions` table. On the four pages that do not use the filters, the bar shows the sentence "This page always shows everything; the filters apply to the other pages."

**Loading and errors.** While a page loads, it shows "Loading…". When a request fails, the page shows "This page could not load." with the status and the server's message. When the user moves to another page before the first has loaded, the late answer is dropped.

**Missing values.** A value that was not recorded is shown as a dash, never as 0. Three kinds of value are shown as a dash also when they are 0: a cost, an active time, and a count of failures in the Sessions table. For cost this matters: every Claude Code session has a stored cost of 0 because its transcript carries no price, so its cost is shown as a dash, and the cost figures on every page are in effect the cost of OpenCode sessions only.

**No refresh while open.** The page does not refresh itself. No timer exists in any page file at `aee499f`, and the page does not use the WebSocket address the server still offers. Figures change only when the user changes page, changes a filter, or reloads. The entry PRD's requirement PRD-F asks for a summary that refreshes itself, so this is a gap (QUES-BA).

**Recorded text is never treated as markup.** Prompts, tool arguments, and file paths are shown exactly as recorded; the page modules build the page from text nodes and never parse recorded text as HTML (`test_pages_never_parse_recorded_text_as_markup` in `tests/python/test_dashboard_v2.py`). The knowledge graph view, which is a separate file shown inside the Evolution page, does not follow this rule (QUES-BK).

**Requests and caching.** Every request the page makes starts from the site's origin, which is the scheme, host, and port without any user name or password. A page opened with the login in its address, as in `http://user:password@host:8099/`, therefore works; before PR #32 (commit `6d8d8eb`) every request from such a page failed (`test_requests_are_built_from_the_origin`). The server sends every page file with the header `Cache-Control: no-cache`, which makes the browser ask whether a file changed before using its stored copy, so the browser cannot run an old module together with a new one (`test_static_files_must_be_revalidated`).

## DSGN-BG: Overview

This section implements PRD-BE for the first page. The page reads `/api/v2/pulse`, `/api/v2/friction`, `/api/v2/adoption`, and, after the rest is shown, `/api/v2/memory-roi`.

The heading states three counts in words: sessions, prompts, and tool calls, with the number of projects and the filters in effect. Below it are five blocks.

| Block | What it shows | Source of truth |
|---|---|---|
| When you work | A grid of weekday by hour in local time; brighter means more prompts. A sentence names the three-hour window with the most prompts and its share. | `messages` (prompts, by `ts`) |
| Eight figures | See the next table. | See the next table. |
| What stands out | Up to seven sentences: the tool with the most failures, the tool with the highest failure rate, up to three little-used capabilities, and up to two warnings from the Memory page. | `tool_calls`; the Memory page's sources (DSGN-BI) |
| Sessions per day | One column per local calendar day, split by agent. The span is the last 90 days, or the chosen time range. Days without sessions are shown as empty columns. | `sessions.created_at`, `sessions.ide` |
| Latest sessions | The eight newest sessions; a row opens the session detail (DSGN-BJ). | `sessions`, `session_stats`, `messages` |

| Figure | How it is computed | Source of truth |
|---|---|---|
| Sessions | Number of sessions that match the filters. | `sessions` |
| Prompts | Number of prompts in those sessions. | `messages` |
| Tool calls | Number of tool calls in those sessions. | `tool_calls` |
| Active time | Sum of active time. | `session_stats.duration_min` |
| Output tokens | Sum of output tokens. | `session_stats.tokens_output` |
| Served from cache | Tokens read from the cache divided by the sum of those and the input tokens. | `session_stats.tokens_cache_read`, `tokens_input` |
| Cost | Sum of cost; labelled "OpenCode sessions only". | `session_stats.cost` |
| Tool failures | The failure rate, with the two counts behind it. | `tool_calls.is_error` |
| Active in the last 30 minutes (heading) | Sessions whose last recorded event is less than 30 minutes old. | `sessions.closed_at` |

The "What stands out" sentences use fixed limits. A tool is considered only when at least 20 of its calls have a known outcome. The highest-rate sentence needs at least 100 such calls and a rate of 5% or more. A capability is named when it appears in under 5% of sessions and is one of plan mode, subagents, workflows, memory recall, or git worktrees.

## DSGN-BH: Insights

This section implements PRD-BE. The page reads `/api/v2/friction`, `/api/v2/adoption`, `/api/v2/prompts`, `/api/v2/shape`, and `/api/v2/cost`. It has five sections, each opening with one or two findings written as sentences.

| Section | What it shows | Source of truth |
|---|---|---|
| Where tools fail | Per tool that has failures (the 40 with the most): failures, calls with a known outcome, failure rate, failures followed at once by the same tool, and sessions. A row opens the grouped reasons and the most recent failed calls of that tool. Below: the failure rate by month, a note with the number of calls without a known outcome, and the ten sessions with the most failures. | `tool_calls` (`is_error`, `result`, `args`, `ts`), joined to `sessions` |
| Features you use | Twelve capabilities, each with its share of sessions, sessions, calls, a small chart by month, and last use. A row opens the sessions that used it. | `tool_calls.tool` and `tool_calls.args` |
| How you prompt | Number and average length of prompts; a chart of prompt length in six groups; short prompts repeated at least three times; a table that groups sessions by the length of their first prompt; slash commands used; prompts that open by rejecting the last answer, by month, with examples. | `messages`; `tool_calls` for the tool calls per prompt |
| Shape of a session | Sessions by active time in six groups; average active time and tool calls by model and agent, for pairs with at least two sessions; the twelve longest sessions. | `session_stats`, `sessions` |
| Tokens, cache and cost | Per model: sessions with token counts, output tokens, input tokens, tokens read from the cache, cache share, and cost; a note with the number of sessions without token counts; output tokens per day for the 60 most recent days that have sessions. | `session_stats`, `sessions.model` |

Four rules behind these figures are worth stating exactly.

- **Reasons a tool fails.** The reason is the first line of the stored error text, with file paths and numbers blanked so that the same error with different paths groups together. Up to 2,000 of the newest failed calls of the tool are grouped, and the twelve largest groups are shown. A Claude Code call stores its error text only when it failed, and only the first 500 characters.
- **Retried at once.** A failure counts as retried when the next tool call in the same session is the same tool.
- **The twelve capabilities** are fixed in the code: plan mode, subagents, skills, workflows, clarifying questions, task lists, web research, browser automation, MCP tools (tools from a connected tool server), background and scheduled work, memory recall, and git worktrees. Each is recognized by tool name, and two of them (memory recall and git worktrees) also by the text of a shell command. A capability used in a way that leaves no such tool call is not seen.
- **Prompts that reject the last answer** are found by matching the first words of a prompt against a fixed list of eighteen openings in Chinese and English, such as "不对", "no,", and "wrong". The page itself says that the match is rough and misses corrections phrased another way.

## DSGN-BI: Memory

This section implements PRD-BG. The page asks whether the memory work pays off. It reads `/api/v2/memory-roi` and `/api/v2/memories`. It does not use the filters. Memory is treated as a chain of stages, and each stage is measured where it leaves a trace. What the stages do belongs to the [memory platform](../../../../memory-platform/design/memory-platform-design.md); this section states only what the page reads and shows.

| Section of the page | What it shows | Source of truth |
|---|---|---|
| Findings at the top | Up to five sentences, each marked good or bad by a fixed limit (next table), and the number of lessons stored per lookup. | The sources of the sections below |
| From session to reuse | Four bars: sessions recorded, sessions that produced lessons, lessons stored, sessions that looked memory up. | `sessions`; the lesson store; `tool_calls` |
| Capture | Attempts, failed attempts, lessons written, sessions captured, average time, attempts per day, and the eight most common failure reasons. | The file `~/.coworker/memory/audit.log`, one line per attempt |
| What is stored | Number of lessons and of sessions they came from; lessons by kind, state, and project; lessons written per day; most common topics; and the recorded reuse: lessons never marked as used, the median and highest use count, and lessons scored by the curator. | The lesson store, read in full |
| Recall | Lookups and the sessions they happened in, lookups per month, and the fifteen most recent lookups. A lookup is a call of a memory tool, or a shell command that contains `coworker memory query` or `coworker memory search`. | `tool_calls` |
| Handed to new sessions | The number of lesson lines in the memory block of `~/CLAUDE.local.md`, and the size and date of the `MEMORY.md` export. | The file `~/CLAUDE.local.md`; the file `~/.coworker/memory/MEMORY.md` |
| Session summaries | How many sessions have a summary, when the summaries were written, and how many summaries have each of nine fields filled in. | `session_summaries`, `sessions` |
| Browse the lessons | A list of lessons, newest first, with a search box and choices for kind, state, and project. A row opens the full lesson and the session it came from. | The lesson store |

| Finding | Marked bad when |
|---|---|
| Capture attempts that failed | 20% or more of the attempts failed |
| Sessions in which memory was looked up | The number is at most 2, or at most one twentieth of all sessions, whichever is larger |
| Lessons in the memory block of `~/CLAUDE.local.md` | The block holds no lesson line |
| Sessions that have a summary | Fewer than 20% have one |

Four boundaries are part of the contract.

- **Reading does not count as a use.** The page reads the lesson store by listing it, not by searching it, so opening the page or browsing lessons does not raise any lesson's use count. Before PR #29 (commit `125bc0f`) each view raised the count of the lessons it showed. The page therefore shows a caveat under the reuse figures: use counts were raised by dashboard views until 2026-11-25 and overstate real recall.
- **An unreadable store is not shown as empty.** When the lesson store cannot be read, the sections that depend on it show the error text, and the stored-lesson bars show no value, not 0 (`test_an_unreadable_store_is_reported_not_zeroed`).
- **A placeholder is not a lesson.** A comment line inside the memory block is not counted (`test_a_placeholder_block_counts_as_no_lessons`).
- **Unreadable log lines are counted, not shown.** A line of the audit log that does not have the expected form is left out of every capture figure. The server returns how many such lines there were, but the page does not show that number.

One label on this page disagrees with the code. The Session summaries section says the summaries are written by `coworker memory train`. At `aee499f` the only code that writes the `session_summaries` table is reached from `coworker knowledge summarize` and `coworker knowledge analyze` (QUES-BH).

## DSGN-BJ: Sessions and the session detail

This section implements PRD-BH. It describes the Sessions page as it is at `aee499f`; see "Not in this part" at the top. The page reads `/api/v2/sessions` and, for an opened row, `/api/sessions/{id}/timeline`.

**The list.** The heading states how many sessions match the filters. The page asks the server for at most 200 sessions; when more match, it says that the first 200 are listed and that the filters reach the rest. The table shows 50 rows and a button that shows 50 more.

| Column | What it shows | Source of truth |
|---|---|---|
| Started | Start time, in local time | `sessions.created_at` |
| Project | Project name | `sessions.project` |
| Agent | The AI tool | `sessions.ide` |
| Model | Model name; a dash when none was recorded | `sessions.model` |
| Opening prompt | The first 160 characters of the session's first prompt | `messages` |
| Prompts | Number of prompts | `messages` |
| Tool calls | Number of tool calls | `session_stats.tool_count` |
| Failures | Number of failed tool calls; a dash when none | `tool_calls.is_error` |
| Active | Active time | `session_stats.duration_min` |
| Cost | Cost; a dash for a session without one | `session_stats.cost` |

**Two kinds of sorting.** Five links above the table choose the order in which the server picks the 200 sessions: newest, longest, most tool calls, most failures, and highest cost. An order the server does not know falls back to newest (`test_an_unknown_sort_falls_back_instead_of_reaching_sql`). Separately, a click on a column heading sorts the rows already loaded, inside the browser; a second click reverses the order, and rows without a value stay last in both directions.

**Column widths.** The user can set the width of each column of this table by dragging the right edge of its heading. This was added by PR #72 (commit `59e3922`) and applies to the Sessions table only.

- A column cannot be made narrower than 40 pixels.
- Dragging one edge changes only that column. The other columns keep their widths, the table becomes as wide as the sum of its columns, and it scrolls sideways inside its frame when it is wider than the page.
- The widths are saved in the browser's local storage under the key `coworker.colwidths.sessions`, so they survive a reload and a change of filter. They are kept per browser, not per user or machine.
- Saved widths are used only when every column of the table has a saved width of at least 40 pixels. Otherwise the table uses its automatic layout.
- A double-click on any edge returns the table to its automatic layout and removes the saved widths.
- A click on an edge without dragging changes nothing.
- When the browser's storage is switched off, a resize still works but lasts only until the table is drawn again.

**A long model name cannot hide the Cost column.** A model name is shown in a box at most 14 rem wide and wraps inside it. Before PR #71 (commit `0332387`) a model name of 68 characters without spaces pushed the Cost column out of view (`test_a_long_model_id_cannot_widen_the_session_tables`).

**The session detail.** A click on a row, or the Enter or space key on a focused row, opens the session's detail under the row. Every table on the dashboard that lists sessions opens the same detail. It shows the session id, the branch when one is recorded, the prompts the user wrote, and a timeline of every message and tool call in time order, 60 at a time; a timeline row opens the full text or the tool's arguments and result. File operations are part of the timeline data but are not shown. The source is `messages`, `tool_calls`, and `file_ops`. The entry PRD's requirement PRD-G also asks for the session's summary and statistics; the detail does not show them at `aee499f` (QUES-BG).

No test exercises the resizing, the sorting in the browser, or the opening of a row; `test_the_sessions_table_has_columns_the_user_can_drag` checks only that the code for it is present (QUES-BL).

## DSGN-BK: Tools and skills, Files, and Projects

This section implements PRD-BE for three pages that list what was used.

**Tools and skills** reads `/api/v2/tools`. Tools are grouped into "Built-in" and one group per connected tool server, and the group is worked out from the tool's name. Each tool row shows calls, sessions, failure rate, average time, and last use, all from `tool_calls`. The average time uses only calls that have a recorded duration; Claude Code calls imported from a transcript have none, so a tool that only Claude Code used shows a dash. A row opens the grouped reasons the tool fails and the sessions that used it most recently. That list of sessions comes from the older address `/api/tool-sessions`, which does not apply the filters (QUES-BI). Below the groups, a Skills table lists each skill loaded through the Skill tool with its loads, sessions, and last use, from `tool_calls` rows whose tool is `Skill`; the 80 most loaded are returned.

**Files** reads `/api/v2/files`. The heading states the number of files touched, the reads, and the edits, counted over every file operation that matches the filters. Below it, a tree of project, folder, and file shows edits, reads, and for a file the time it was last touched. The tree holds only the 1,500 most-touched files, and the page says so when there are more. An edit is a `file_ops` row whose operation is `write` or `edit`; a read is a row whose operation is `read`. The source is `file_ops`, with the project taken from the file operation or else from its session.

**Projects** reads `/api/v2/projects`. Each project row shows sessions, the agents used, tool calls, active time, output tokens, cost, and the time of the last session. The sources are `sessions` for the first two and the last, and sums over `session_stats` for the rest. Sessions without a project name are shown as one row named "(none)". A row opens the project's 15 newest sessions and a link that sets the Project filter for every page.

## DSGN-BL: Rules, Evolution, and Data health

This section implements PRD-BI and the coverage half of PRD-BF. None of these three pages uses the filters.

**Rules** reads `/api/v2/rules`. It shows the standing rules for agents in three groups (safety, requirements, habits) and a fourth for any other category, each rule with its text, its evidence, its id, and a switch. The page states how many rules are on and the path of the rules file, by default `~/.coworker/rules.yaml`. Moving a switch sends one request that changes the rule and writes the rules that are on into the `CLAUDE.local.md` of every project folder that takes the rules; the page then says into how many folders the change was written. When the request fails, the switch stays as it was and the page says "Not saved" with the reason. What a rule is, and which folders take the rules, belongs to the [standing rules](../../standing-rules/design/standing-rules-design.md) feature. The page was added by PR #35 (commit `d44cac8`) and PR #42 (commit `2784a67`).

**Evolution** reads `/api/evolution/overview`, `/api/evolution/skills`, and `/api/evolution/pending`. It shows five figures, a table of skills that agents wrote, a table of drafts, and the knowledge graph.

| Figure | How it is computed | Source of truth |
|---|---|---|
| Evolution score | The share of sessions with a Skill call times 40, plus 5 for each active agent-written skill (counting at most as many skills as there are sessions), cut to a whole number and capped at 100. | `tool_calls`, `sessions`; the `usage.json` files |
| Skills written by agents | Number of folders under `~/.coworker/skills/` whose `usage.json` says the skill was written by an agent. | `~/.coworker/skills/*/usage.json` |
| Sessions that reused one | Sessions with at least one Skill call divided by all sessions. | `tool_calls`, `sessions` |
| Lessons stored | Number of lessons in the lesson store that an agent wrote. | The lesson store |
| Drafts awaiting review | Number of `*.json` files in `~/.coworker/pending/skills/`. | That folder |

Two of these figures do not measure what their label says. "Sessions that reused one" counts a session that loaded any skill, not only a skill an agent wrote (QUES-BF). "Drafts awaiting review", and the drafts table below it, count every draft file in the folder, also the ones already approved, rejected, or expired, because each of those steps changes a status field inside the draft's file and leaves the file in place (QUES-BF).

A skill row opens the skill's description and text and three buttons that set its state to active, pending, or inactive. In the skills table the Loads and Last used columns come from the skill's `usage.json`, while the Sessions column is counted from `tool_calls`. A draft row opens its description and the buttons Approve and Reject. What approving a draft does belongs to the memory platform (its DSGN-F). The knowledge graph opens inside a frame from the separate file `graph.html`, which reads `/api/graph`.

**Data health** reads `/api/v2/health`. It is the page behind PRD-BF: it states for eight fields how many records have the field recorded, and warns when a field covers fewer than 60% of its records.

| Field | Counted as recorded when | Out of |
|---|---|---|
| Model recorded | `sessions.model` is not empty | all sessions |
| Start time recorded | `sessions.created_at` is not empty | all sessions |
| Token counts | `session_stats` has input or output tokens above 0 | all sessions |
| Cost | `session_stats.cost` is above 0 | all sessions |
| Project name normalized | `sessions.project` is not empty and does not start with `-` | all sessions |
| Session summary | A row exists in `session_summaries` | all sessions |
| Tool call outcome known | `tool_calls.is_error` has a value | all tool calls |
| Tool call duration | `tool_calls.duration_ms` is above 0 | all tool calls |

The note beside "Session summary" repeats the wrong command name described in DSGN-BI (QUES-BH).

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-BA | The entry PRD's PRD-F requires a summary that refreshes itself, and the page at `aee499f` never refreshes. Restore a refresh, or drop the requirement? | Open. The rebuilt page (PR #31) has no timer and does not use `/ws`. The four additions of tracker ticket 16 include a live state for sessions, which may answer this; that work is not read here. Ask the owner. | cicidi | no |
| QUES-BF | Should "Sessions that reused one" count only agent-written skills, and should "Drafts awaiting review" count only drafts whose status is pending? | Open. Both figures count more than their label says: any Skill call, and every draft file whatever its status. | cicidi | no |
| QUES-BG | Should the session detail show the session's summary and statistics, as the entry PRD's PRD-G requires? | Open. The detail shows the prompts and the timeline only. The older address `/api/sessions/{id}` still returns the summary and statistics, but the page does not read it. | cicidi | no |
| QUES-BH | Which command writes session summaries, and should the two labels that say `coworker memory train` be corrected? | Read from the code at `aee499f`: only `coworker knowledge summarize` and `coworker knowledge analyze` reach the code that writes `session_summaries`. Whether `memory train` was meant to do so is UNKNOWN; ask the owner of the memory platform specification. | cicidi | no |
| QUES-BI | Should the list of sessions under a tool on the Tools and skills page follow the filters? | Open. The tool rows follow the filters; the opened list reads `/api/tool-sessions`, which has no filter parameters. | cicidi | no |
| QUES-BK | Should the knowledge graph view stop building HTML from graph labels? | Open. `static/graph.html` puts node labels, node types, community names, and relation names into the page as HTML. The test that forbids this covers only the modules in `static/app/`. A label that contains markup would be run as part of the page, and the page can send write requests. Whether a label can contain such text depends on how the memory platform builds the graph, which was not read here. | cicidi | no |
| QUES-BL | Should the dashboard have a test that opens the page in a browser? | Open. Every page test at `aee499f` reads the source text of the page files or calls the server. No test clicks a page, sorts or resizes a table, or opens a row. The owner's rule in the global instructions asks for a browser check after any dashboard change; it is done by hand. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-BF to DSGN-BL for PRs #27, #29, #31, #32, #35, #42, #71, and #72, and QUES-BA, QUES-BF to QUES-BI, QUES-BK, and QUES-BL |
