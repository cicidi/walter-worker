---
feature: analytics-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Design: endpoints

This is a part of the [analytics dashboard design](analytics-dashboard-design.md) (file `analytics-dashboard-design.md`). It lists every address the dashboard server answers at commit `aee499f`, what each returns, and which table or file it reads. The entry file's section DSGN-C lists the addresses as they were at commit `634adf1`; since then PR #31 (commit `4056147`) added a second set under `/api/v2/`, which is what the page now reads.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`. An identifier with one letter, such as PRD-C, refers to the entry files.

The requirement this part serves is PRD-BF in the [PRD part](../prd/analytics-dashboard-prd-findings-and-access.md): a figure must be traceable to its source. What each page does with these answers is in the [pages part](analytics-dashboard-design-pages.md). The login that covers every address is in the [service and access part](analytics-dashboard-design-service-and-access.md).

Every statement below was read from `src/coworker/dashboard/app.py`, `queries_v2.py`, `queries_memory_roi.py`, `queries.py`, `queries_analytics.py`, and `queries_evolution.py` at commit `aee499f`. No address was called to write this document.

## Terms

| Term | Meaning |
|---|---|
| Endpoint | One address of the server, such as `/api/v2/pulse`, that answers with data in JSON form. |
| Read endpoint | An endpoint that only returns data. It is called with the HTTP method GET. |
| Write endpoint | An endpoint that changes something on the machine. It is called with the HTTP method POST. |
| Filter parameters | The four optional parameters `ide`, `model`, `project`, and `days` that the page's filter bar sends. |
| `analytics.db` | The SQLite database `~/.coworker/analytics/analytics.db`. Table names in this document are tables of that database. |
| Lesson store | The store of lessons kept by the [memory platform](../../../../memory-platform/design/memory-platform-design.md). |

## DSGN-BM: The read endpoints the page uses

At `aee499f` the server answers 58 read endpoints: 17 under `/api/v2/` and 41 older ones. The page reads all 17 new ones and 7 of the older ones.

**The filter parameters.** Twelve of the new endpoints take the filter parameters. A filter keeps the sessions that match, and the endpoint computes its answer from those sessions and their messages, tool calls, and file operations.

| Parameter | Keeps a session when |
|---|---|
| `ide` | Its AI tool (`sessions.ide`) equals the value |
| `model` | Its model equals the value. A session without a model has the model `unknown`. |
| `project` | Its project (`sessions.project`) equals the value |
| `days` | Its start time (`sessions.created_at`) is within that many days before now. A value of 0, a negative value, or no value means all time. |

**The endpoints.** In the table, "filters" in the second column means the endpoint takes the filter parameters.

| Endpoint | Parameters | Returns | Source of truth |
|---|---|---|---|
| `/api/v2/filters` | none | The values offered in the filter bar, each with its number of sessions | `sessions` |
| `/api/v2/pulse` | filters | The Overview figures, the per-day series, sessions per day by agent, prompts by weekday and hour, and the eight newest sessions | `sessions`, `session_stats`, `messages`, `tool_calls` |
| `/api/v2/friction` | filters | Per tool with failures: calls, known outcomes, failures, rate, retries, sessions; the rate by month; the ten sessions with the most failures; the number of calls without a known outcome | `tool_calls`, `sessions` |
| `/api/v2/friction/tool` | filters, `tool` | For one tool: the number of failed calls read (at most 2,000), the twelve most common reasons, and the 30 newest failed calls with the first 400 characters of their arguments and result | `tool_calls` |
| `/api/v2/adoption` | filters | For each of twelve capabilities: calls, sessions, share of sessions, first and last use, sessions by month | `tool_calls`, `sessions` |
| `/api/v2/adoption/sessions` | filters, `key` | The 40 newest sessions that used one capability. An unknown key returns an empty list. | `tool_calls`, `sessions` |
| `/api/v2/prompts` | filters | Prompt count, average length, length groups, sessions grouped by opening prompt, repeated short prompts, corrections by month with 25 examples, slash commands | `messages`, `tool_calls` |
| `/api/v2/shape` | filters | Sessions by active time, averages by model and agent, the twelve longest sessions | `session_stats`, `sessions` |
| `/api/v2/cost` | filters | Per model: token sums, cost, cache share, sessions with tokens; per day: input tokens, output tokens, cost | `session_stats`, `sessions` |
| `/api/v2/sessions` | filters, `limit`, `offset`, `sort` | The number of matching sessions and one page of them. `limit` is kept between 1 and 200. `sort` is one of `recent`, `longest`, `tools`, `errors`, `cost`; any other value means `recent`. | `sessions`, `session_stats`, `messages`, `tool_calls` |
| `/api/v2/tools` | filters | Per tool: calls, sessions, average and longest time, known outcomes, failures, rate, last use, and its group; and the 80 most loaded skills | `tool_calls` |
| `/api/v2/files` | filters | Totals over every file operation, and the 1,500 most-touched files with reads, edits, sessions, and last touch | `file_ops`, `sessions` |
| `/api/v2/projects` | filters | Per project: sessions, agents, last session, tool calls, active time, cost, tokens | `sessions`, `session_stats` |
| `/api/v2/health` | none | For eight fields, how many records have the field recorded | `sessions`, `session_stats`, `session_summaries`, `tool_calls` |
| `/api/v2/memory-roi` | none | The evidence for the Memory page: capture, store, recall, what is handed to new sessions, summaries, the four bars, and the findings | `~/.coworker/memory/audit.log`; the lesson store; `tool_calls`; `~/CLAUDE.local.md`; `~/.coworker/memory/MEMORY.md`; `session_summaries` |
| `/api/v2/memories` | `q`, `project`, `type`, `state`, `limit` | Lessons, newest first, that match the search words and the three choices. `limit` is kept between 1 and 1,000. | The lesson store |
| `/api/v2/rules` | none | The path of the rules file, the number of rules, the number switched on, and the rules | The rules file, by default `~/.coworker/rules.yaml` |

Three contracts hold for these endpoints.

- **An empty or new database gives an answer, not an error.** `test_every_v2_route_answers` calls fourteen of them against a test database and expects status 200.
- **A value that was not recorded is returned as empty, not as 0.** A rate with no known outcomes behind it is empty. The store section of `/api/v2/memory-roi` is empty and an error text is returned beside it when the lesson store cannot be read. `/api/v2/memories` returns no rows and the error text in that case.
- **Reading the lesson store does not count as a use.** Both memory endpoints list the store and never search it (`test_browse_filters_and_never_searches`).

**The seven older read endpoints the page still uses.**

| Endpoint | Used by | Returns | Source of truth |
|---|---|---|---|
| `/api/sessions/{id}/timeline` | The session detail on every page | Every message, tool call, and file operation of one session in time order | `messages`, `tool_calls`, `file_ops` |
| `/api/tool-sessions` | Tools and skills, an opened tool row | The sessions that used one tool most recently. It takes `tool` and `limit` and no filter parameters. | `tool_calls`, `sessions` |
| `/api/evolution/overview` | Evolution | The five figures of that page | See the pages part, DSGN-BL |
| `/api/evolution/skills` | Evolution | The skills with their state and use | `~/.coworker/skills/*/usage.json`; `tool_calls` |
| `/api/evolution/skills/{name}` | Evolution, an opened skill row | One skill with its description and text. An unknown name gives status 404. | The skill's `usage.json` and `SKILL.md` |
| `/api/evolution/pending` | Evolution | Every draft file, newest first | `~/.coworker/pending/skills/*.json` |
| `/api/graph` | The knowledge graph view | The nodes and links of the memory graph with their current weights | The memory graph kept by the memory platform |

## DSGN-BN: The write endpoints

Six endpoints change something. Each needs the header `X-Coworker-Dashboard: 1` and answers status 403 without it; that guard is described in the entry file and is unchanged. When a password is set, each also needs the login.

| Endpoint | What it changes | The page has a control for it |
|---|---|---|
| `POST /api/evolution/approve/{id}` | Approves a draft skill. An unknown id gives status 404. | yes, on Evolution |
| `POST /api/evolution/reject/{id}` | Rejects a draft skill. An unknown id gives status 404. | yes, on Evolution |
| `POST /api/evolution/skills/{name}/status` | Sets a skill's state to `active`, `pending`, or `inactive` in its `usage.json`. Another value gives status 400; an unknown skill gives 404. | yes, on Evolution |
| `POST /api/v2/rules/{rule_id}?enabled=` | Switches one rule on or off in the rules file, writes the rules into the folders that take them, and returns the rule with the list of files written. An unknown rule gives status 404. | yes, on Rules |
| `POST /api/memory/refresh-snapshot` | Rewrites the memory block in `~/CLAUDE.local.md` | no |
| `POST /api/memory/reset-circuit` | Resets the memory platform's circuit breaker | no |

The rule switch was added by PR #35 (commit `d44cac8`). Its tests are `test_the_api_switches_a_rule`, `test_the_switch_needs_the_dashboard_header`, and `test_switching_an_unknown_rule_is_a_404` in `tests/python/test_rules.py`. The entry file says the page can reach only one write action; at `aee499f` it has controls for four, and the two memory endpoints have none (QUES-BJ).

## DSGN-BO: The older endpoints that are still served

The rebuilt page kept every older address working: PR #31 changed none of them. At `aee499f` 34 older read endpoints and the WebSocket address `/ws` are served and are not read by any page file. They remain reachable by anyone who can reach the dashboard, and each is covered by the login when a password is set.

| Group | Endpoints | Source of truth |
|---|---|---|
| Sessions | `/api/overview`, `/api/sessions`, `/api/sessions/{id}`, `/api/sessions/{id}/messages`, `/api/daily-sessions`, `/api/activity`, `/api/features`, `/api/projects` | `sessions`, `session_stats`, `messages`, `tool_calls`, `file_ops`, `session_summaries`, `skills`, `knowledge` |
| Skills and tools | `/api/skills`, `/api/skill-sessions`, `/api/skill-detail`, `/api/skill-timeline`, `/api/skill-session-ids`, `/api/skill-mentions`, `/api/tools`, `/api/tool-detail` | `skills`, `tool_calls`, `sessions` |
| Files | `/api/files`, `/api/top-files`, `/api/file-stats`, `/api/file-summary`, `/api/file-detail`, `/api/hotspots` | `file_ops`, `sessions` |
| Errors | `/api/errors`, `/api/session-errors` | `tool_calls`, `sessions` |
| Models and cost | `/api/models`, `/api/model-usage`, `/api/cost-analytics`, `/api/efficiency`, `/api/data-quality` | `sessions`, `session_stats`, `session_summaries`, `tool_calls` |
| Knowledge and memory | `/api/knowledge`, `/api/knowledge/{id}/sessions`, `/api/memory-stats`, `/api/evolution/experiences`, `/api/evolution/experiences/{id}` | `knowledge`, `knowledge_sessions`, `session_summaries`, `skills`, `sessions`; the lesson store |
| Live | `/ws` | The same data as `/api/overview`, sent each time the client sends a message |

What each of these returns is described in the entry file's DSGN-C. PR #27 (commit `d75fd65`) and PR #29 (commit `125bc0f`) changed six behaviours there, and the entry file still states the earlier ones:

- `/api/overview` counts a session as active when its last event is less than 30 minutes old, and its recent sessions carry their message and tool counts.
- `/api/daily-sessions` returns one entry for every local calendar day of the span, with 0 for a day without sessions. Before, it returned the last days that had sessions, so a 14-day chart could span seven weeks.
- `/api/models` no longer multiplies each token and cost sum by the session's number of tool calls (`test_models_sums_are_not_multiplied_by_tool_calls`).
- `/api/skill-detail` and `/api/skill-timeline` find a skill by the name in the call's arguments. Before, they always returned nothing (`test_skill_detail_matches_name_in_args`).
- `/api/errors` counts failures from the recorded outcome of each call, not from the word "error" in its output, and also returns how many calls have no recorded outcome (`test_errors_use_the_error_flag_not_the_text`).
- `/api/evolution/overview` and `/api/evolution/experiences` list the lesson store and never search it, so they no longer raise use counts; the overview counts the whole store and the list returns the 200 newest (`tests/python/test_evolution_mem0_reads.py`).

`/api/file-summary` was added by PR #27 and returns totals over every file operation (`test_file_summary_counts_every_op`). The test `test_no_get_route_returns_5xx` in `tests/python/test_dashboard.py` calls every read endpoint that has no variable part in its address and expects no server error.

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-BJ | Should the 34 older read endpoints, `/ws`, and the two memory write endpoints that no page uses be removed? | Open. They are served, tested for not failing, and unused by the page at `aee499f`. Whether a script or another tool on the owner's machine calls them is UNKNOWN; ask the owner before removing any. The entry file's QUES-F asked a related question about write actions without a control. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-BM to DSGN-BO for PRs #27, #29, #31, and #35, and QUES-BJ |
