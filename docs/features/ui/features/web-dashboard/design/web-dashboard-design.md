---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Web Dashboard — Design

Requirements are in the [PRD](../prd/web-dashboard-prd.md). Decisions are in the [decision history](../decision-history/web-dashboard-decision-history.md). Behavior below was read from the code at commit `a0f4ce0`, except DSGN-B, DSGN-D, and the login, which were read again at `ac18924` on 2026-12-13; where it does not meet a requirement, the gap is an Open Question.

## Problem Statement

The analytics database holds months of sessions, but SQL is not how a developer wants to look at last week. Some state also needs a person's decision, such as whether a proposed skill should be promoted, and that decision is easier to make while looking at the evidence.

## Solution

A small FastAPI server (FastAPI is a Python web framework; uvicorn is the server that runs it) serves a static single-page front end and a JSON interface over the local analytics database and stores. The front end is plain HTML, JavaScript, and CSS. Write actions sit behind a header that only the page's own script sends.

## User Stories

The user stories are in the [PRD](../prd/web-dashboard-prd.md#user-stories).

## Implementation Decisions

The default bind is `127.0.0.1` because the data includes full prompts (ARD-F). A login is asked for when a password is set, and the server refuses to listen beyond the loopback address without a password (ARD-N). A cross-site write is blocked by requiring the header `X-Coworker-Dashboard: 1` on every write request, which a page on another site cannot send without the browser asking this server first (ARD-C). The header protects only against a page whose origin differs from the dashboard's. It does not protect against DNS rebinding, an attack in which a foreign site makes the browser treat that site as the dashboard's own origin. Against that the server, when it has no password, answers only requests addressed to `localhost`, `127.0.0.1`, or `[::1]`. With a password set, requests to any name are answered, because the browser has no login for the foreign name. The server offers no WebSocket, since browsers let any site open one.

## Design

### DSGN-A — Starting the server

`ww analytics dashboard [--port 8099] [--host 127.0.0.1] [--db PATH]` starts uvicorn. `--db` sets the environment variable `WW_ANALYTICS_DB`, which names the database file, for the run and restores the old value afterwards. Without `--db` the server uses that variable if it is set, else `~/.ww/analytics/analytics.db`. Any host other than the literal `127.0.0.1` or `::1` prints a warning. A host other than `127.0.0.1`, `::1`, and `localhost` is refused unless the setting `dashboard.password` is set (core-cli DSGN-K), in the environment variable `WW_DASHBOARD_PASSWORD` or in the settings file. With a password set, every request needs HTTP Basic Auth, on the loopback address too, and an address that sends ten wrong passwords within five minutes gets 429 until the oldest of them is five minutes old, even for the right password (ARD-N). A request without a login does not count as a wrong password. Without a password, a request addressed to a name other than `localhost`, `127.0.0.1`, or `[::1]` gets 403, and so does a request that did not come in on the loopback address, whatever name it gives: a program in the network can write `localhost` into its request. This implements PRD-A.

A password that is set and leads to no value closes the dashboard: every request gets 503. This is the case when its variable is not set, when its command fails, prints nothing or takes longer than ten seconds, when it stands in the settings file as text, and when that file is damaged and names a password. The value is read again for each request, so the dashboard opens by itself when the password can be read again. Requests that come during a read wait for that one, so many requests without a login cannot use up the server's threads with a slow command. The server starts in this state too, and says why. The answer to a request from the machine itself holds the reason, and `ww check` repeats it; a request from the network is told only to run `ww check` there. The reason names the variable or the file and never the command or what it printed.

This clause covers PRD-FT, PRD-GD.

The page also works when it is opened with the login in its address. The browser asks for each file of the page anew (`Cache-Control: no-cache`), so old and new files never mix.

<a id="dsgn-b"></a>

### DSGN-B — Pages

The groups and pages of the left column are in [DSGN-CN](#dsgn-cn). There are five filters: an agent (the AI tool), a model, a project, a time range and "Only mine". All five stand above Overview, Session history, Tools and skills, Files, Projects and Insights. Memory, Data health and Evolution cover every agent, model and project over all time, so only "Only mine" stands above them. Live, Rules and Settings have no filter. The filters are kept in the address, so a filtered page can be linked. A page whose data cannot be loaded says so, with a button that tries again. The search of sessions does the same. The Live page keeps its last states, with their times standing still. It says since when they are old and why, and offers the same button. It goes on asking every three seconds, and the first answer takes the notice away. As long as it has had no answer yet, it says that instead of "no session runs". When a browser gets no answer at all, it gives no reason of its own, so the page says that the dashboard's server does not answer. Every page inserts text as text, never as markup (PRD-FV). This implements PRD-B.

The Overview asks for its figures again every minute and when the user comes back to its browser tab, and it is drawn again only when the figures have changed. It holds still while the user reads an opened row, has text selected, or moves through the page with the keyboard, and it asks nothing while its tab is hidden. When the server does not answer, the last figures stay. This implements PRD-F. The line on the memory store is read once per visit. The Live page follows the sessions (DSGN-CB).

Above the opening prompt, a list of sessions shows the name the session has on the Live page, so that a session seen there can be found again after it ended. This is the name the user gave the session, else the one the agent made up. A session without a name shows the opening prompt alone. The Session history takes the full width of the window, as the Live page does. The importer stores the name (`sessions.name`): Claude Code writes it into the transcript as `custom-title` or `ai-title`, OpenCode into `session.title`. Keeping the name was the owner's decision for the Live page (session `7e0f5b0a`, 2026-12-14); showing it in the lists of past sessions follows from it and is our inference.

The Session history gets every session that matches the filters in one answer and draws 50 at a time, so a click on a column's head sorts all of them and the oldest can be reached. On 2026-12-14 the answer for all 519 sessions took 21 ms and 315 KB, and for 3,940 sessions 34 ms. A row that is open stays open when more rows are shown or the order changes, in every table.

Clicking a row of the Session history opens that session's figures, prompts, and timeline (DSGN-C). This implements PRD-G.

In a table of sessions a long model name is cut, and pointing at it shows it whole (PRD-EX).

The edge of a column of the session table can be dragged, and the browser keeps the width (PRD-EY).

This clause covers PRD-FB, PRD-FC, PRD-FD, PRD-FW.

<a id="dsgn-c"></a>

### DSGN-C — Read interface

All read endpoints are `GET` under `/api/`. Today's page reads mainly the endpoints under `/api/v2/`. Those marked "filters" take `ide`, `model`, `project`, `days`, and `mine`, the filters of DSGN-B; `days=0` means all time. Those marked "mine" take only `mine`. With `mine=true` both leave out the sessions a script ran ([DSGN-CS](#dsgn-cs)). `tests/python/test_dashboard_spec.py` fails when an endpoint of the code is missing here.

| Endpoint | Page | Returns |
|---|---|---|
| `/api/v2/filters` (filters) | the filter bar | The agents, models, and projects there are, with their number of sessions, which only `mine` narrows; `left_out`, how many sessions `mine` leaves out under the other filters |
| `/api/v2/pulse` (filters) | Overview | Totals, sessions, prompts and tool calls per day, the hours of the week, and the latest sessions |
| `/api/v2/friction` (filters), `/api/v2/friction/tool?tool=` (filters) | Overview, Insights, Tools and skills | Failures per tool and month, and the sessions with the most; for one tool, the grouped reasons and the latest failed calls |
| `/api/v2/adoption` (filters), `/api/v2/adoption/sessions?key=` (filters) | Overview, Insights | How often each feature of the agent is used, and the sessions that used one |
| `/api/v2/prompts`, `/api/v2/shape`, `/api/v2/cost` (filters) | Insights | The user's prompts and corrections; the length of sessions; tokens and cost per model and day |
| `/api/v2/sessions?limit=&offset=&sort=` (filters) | Session history | Sessions with their figures, name, opening prompt, and resume command; at most 10,000 at once |
| `/api/v2/sessions/live` | Live, Session history | The running sessions and their states (DSGN-CB) |
| `/api/v2/sessions/{id}/resume` | an opened session | The command that resumes it, or the reason there is none (DSGN-I) |
| `/api/v2/tools`, `/api/v2/files`, `/api/v2/projects` (filters) | Tools and skills, Files, Projects | Use of each tool and skill; reads and writes of each file; totals of each project |
| `/api/v2/tools/sessions?tool=` (filters) | Tools and skills | The latest sessions that used one tool |
| `/api/v2/usage` (filters, without the time range) | Overview | What happened today, in 7 days, in 30 days and in all time (DSGN-DS) |
| `/api/v2/projects/graph` | Projects | Which project of the catalog is upstream of which (DSGN-DT) |
| `/api/v2/skills/order` | Tools and skills | Which skill has to run before which, from the skill-order file (DSGN-DT) |
| `/api/v2/memory-roi` (mine), `/api/v2/memories?q=&project=&type=&state=` (mine) | Memory | What the memory work stores and whether it is used; the stored lessons |
| `/api/v2/memory/own?q=&project=&type=&limit=` (mine) | Memory | The notes of Claude Code's own memory ([DSGN-EM](web-dashboard-design-usage-pages.md#dsgn-em)) |
| `/api/v2/memory/graph-answer?q=` | Memory | What the knowledge graph holds on a question the lessons had no answer to |
| `/api/v2/rules` | Rules | The standing rules and the path of their file |
| `/api/v2/health` (mine) | Data health | For how many sessions or tool calls each field is recorded, over the last 30 days and over all time |
| `/api/v2/settings` | Settings | Every setting, behavior and skill with its value, its default and where it comes from, and the PR mode ([core-cli DSGN-X](../../../../core-cli/design/core-cli-design-settings-page.md#dsgn-x)) |
| `/api/v2/site` | the left column | Whether there are spec pages to link to |
| `/api/v2/look` | the sample page | Made-up sessions, features and figures that show every part in every state ([ui](../../../design/ui-design.md#dsgn-d--one-look) DSGN-D) |

A prompt, on every page, is a message in the user's own words. A transcript files more than that under `user`, so one rule in `src/ww/analytics/prompts.py` decides, and every count, opening prompt, and list of prompts uses it:

| Message | Prompt? |
|---|---|
| Typed text, even when it was sent while Claude was working | yes |
| A skill started with a request, shown as it was typed: `/loop 15 min check the dashboard` | yes |
| Text the user pasted, shown without the marks Claude Code puts around it | yes |
| A skill without a request, or a setting such as `/model` | no; Insights counts commands on their own |
| The summary after a compaction, notices of finished tasks, output of local commands | no |
| Claude Code's note that a turn was stopped, such as `[Request interrupted by user]`, when it is the whole message | no; typed text that begins with a bracket, or that quotes the note, is a prompt |
| A message of another Claude session, which Claude Code opens with `Another Claude session sent a message:` | no |
| A model's name as the very first message, such as `deepseek` | no; the owner's launcher `claude-proxy` hands its own argument on to `claude`. On 2026-12-14 this was the opening of 67 sessions |

In an opened session's timeline the messages that are not prompts carry the mark "system", the user's words the mark "you", and Claude's words the mark "agent".

The endpoints below are older. The page reads all of them but `/api/sessions/{id}` and `/api/sessions/{id}/messages`, which only tests call (ARD-DL). The full documented interface is the OpenAPI description that FastAPI serves at `/openapi.json`; FastAPI also serves it as browsable pages at `/docs` and `/redoc`. Without a password these three paths are public to anyone who can reach the port, like every other endpoint.

| Endpoint | Returns |
|---|---|
| `/api/sessions/{id}` | One session's messages, tool calls, file operations, summary, and statistics |
| `/api/sessions/{id}/summary` | What the session did, with any offers, the time, and the model; `POST` writes it again (DSGN-H) |
| `POST /api/sessions/{id}/offers?name=` | Puts an offered method with the skills that wait for approval (DSGN-L) |
| `/api/sessions/{id}/notes` | The notes that `ww knowledge summarize` stored for the session, or null (DSGN-G) |
| `/api/sessions/{id}/timeline` | Messages, tool calls, and file operations merged in time order; `prompt` holds the user's own words and is null for every other event |
| `/api/sessions/{id}/messages` | One session's messages |
| `/api/graph`, `/api/evolution/overview` (mine), `/api/evolution/skills` (mine), `/api/evolution/skills/{name}`, `/api/evolution/pending` | The memory graph and the skill evolution views |

Every WebSocket connection is refused. There was one at `/ws` until 2026-12-14, which no page used and any website could read (QUES-H).

The database is created with its schema on first access, so an empty or new database gives empty results, not errors, and an unknown session id returns an empty record with status 200. An unknown skill on `/api/evolution/skills/{name}` returns 404. A malformed number in a query parameter gets the framework's automatic 422 response. A limit below 1 gets 422, because in SQLite `LIMIT -1` means no limit; `/api/v2/sessions` treats it as 1 and gives at most 10,000 rows. These rules implement PRD-C. The two session endpoints, `/api/sessions/{id}` and `/api/sessions/{id}/timeline`, implement PRD-G.

This clause covers PRD-FA, PRD-FY.

### DSGN-D — Write interface

| Endpoint | Effect |
|---|---|
| `POST /api/evolution/approve/{id}` | Approves a proposed skill and promotes it to the active skills; 404 when unknown; 409 with the reasons, and the item marked rejected, when it fails the safety check; also 409 when it was rejected before |
| `POST /api/evolution/reject/{id}` | Rejects a proposed skill; 404 when unknown |
| `POST /api/evolution/skills/{name}/status?status=active\|pending\|inactive` | Rewrites that skill's usage record; 400 for a bad status, 404 for an unknown skill, 500 when the record cannot be read or written |
| `POST /api/v2/sessions/{id}/answer` | Gives one answer to what a session waits on, only from this machine; 403, 409, or 422 when refused (DSGN-DH) |
| `POST /api/v2/sessions/{id}/completion` | Changes nothing. Gives the whole text for what is typed in a session's line, or null, only from this machine; 403 or 422 when refused (DSGN-DK) |
| `POST /api/v2/rules/{id}?enabled=true\|false` | Switches a standing rule on or off and writes the change into the folders that take the rules; 404 when unknown; 409 with the reason when a file it needs is wrong or cannot be read |
| `POST /api/v2/settings/{name}` | Changes one setting, behavior or skill where its command changes it, and returns all of them as they stand then; only for the dashboard's own page on this machine. The errors are in [core-cli DSGN-X](../../../../core-cli/design/core-cli-design-settings-page.md#dsgn-x) |

Every write request without the header `X-Coworker-Dashboard: 1` is refused with 403.  From the page a user can change a skill's status, approve or reject a draft (Evolution), and switch a rule (Rules). Refreshing the memory snapshot and resetting the circuit breaker have no endpoint (ARD-CR, ARD-DL). This implements PRD-D.

This clause covers PRD-FX.

### DSGN-E — Figures without data

Not every session has every figure. On 2026-12-14, of 485 sessions, 235 had token counts and 121 had a cost, all of them from OpenCode: Claude Code's transcripts carry no price. Since then the cost of a Claude Code session comes from its status line (DSGN-CX); it is known only for the whole session, so it is not in the table of models on Insights. The columns in the database default to 0, so a 0 there can mean "not recorded". Data health gives the share of sessions that have each figure (`/api/v2/health`), for the last 30 days and for all time: an old gap stays for good, and a new one hides behind the old records. From 2026-11-01 to 2026-12-14 no tool call of Claude Code had a duration, and the page showed that field in green at 67%. Insights counts tokens and cost under the model that gave each reply. Until 2026-12-14 they stood under the model a session used last, and 2.4 of the 13.0 million tokens that Claude Code wrote were under the wrong one, because 17 sessions had changed their model. A session whose replies are not stored still counts with its totals under its own model. Tools and skills gives the median time of a tool, from the call to its result. The wait for the user's approval is in it, and one call that waited a night would dominate an average. The pages keep missing figures apart from zero as the table says; this implements PRD-E.

| Figure | "–" means | A number means |
|---|---|---|
| Tokens, cost | No session in the total has the figure; a total of 0 is given as null | The sum of those that have it. Every page adds how many that is, when it is not all: "from 1 of 29 sessions" on the Overview and above the table of Insights, "1 of 29 sessions" in a column |
| Failures of a session | It made no tool call, or the outcome of none is known | The failures among the calls whose outcome is known; 0 is a real 0 |
| Active time | No time is recorded | The time; a session of less than a minute shows "< 1 min" and counts in the averages and in "under 5 min" |
| Prompts and tool calls on the board | The session runs, but no hook and no import has seen it | What was counted |

Active time is the sum of the gaps between two events of a session, without the gaps over 30 minutes (`active_minutes` in `src/ww/analytics/db.py`). Every way into the database uses it. Until 2026-12-27 a session imported from the hook files got the whole span from start to end instead, 105 hours for one that was worked on for 196 minutes (`new-issues-2026-12-27.md`, ww-n04). The first opening of the database after the update corrects such rows once.

The average number of tool calls per model is taken over the sessions that made a tool call. The `cost` column is declared an integer, but SQLite keeps a fraction in it, so dollar amounts are not cut.

This clause covers PRD-FM, PRD-FN.

A made-up model name is replaced at the import (analytics-listener DSGN-C).

### DSGN-CA — One site

The server offers three places: the home page at `/`, the dashboard at `/dashboard/`, and the specs at `/specs/`. The home page has one entry for the specs and one for the dashboard; the specs entry is inactive while no project has spec pages. The dashboard's left column has "← Home" at its top. A project's spec pages are files its own builder wrote, which know nothing of the site, so the server adds a thin bar at the top of each page as it sends it: Home, All specs, the project, and Dashboard (ARD-CY). The file pages of DSGN-CR get the same bar. "All specs" is `/specs/`, a list of every project with spec pages, made anew each time it opens. The links to the projects' pages are kept in `web/` of the checkout, or in `~/.ww/web` when the server runs from an installed package; the setting `dashboard.web_dir` names another folder (`tests/python/test_web_site.py` `test_the_website_folder_of_an_installed_package`). An address that dates from before the home page, such as `/#/sessions`, leads on to the dashboard. This implements PRD-CA.

This clause covers PRD-FR, PRD-FS.

The home page of the specs is made anew each time it opens, so it does not show a link to a project that is gone.

<a id="dsgn-cn"></a>

### DSGN-CN — The look and the left column

The colors are Benjamin Blue, the owner's own theme: a deep ocean blue background, clay orange as the accent, and yellow, green, and red for what waits, what worked, and what failed. The layout follows CodeBurn, a desktop app that reports what AI coding costs: the left column is divided into named groups, and each part of a page stands in a panel with rounded corners. All text is set in one sans-serif family, and figures in a fixed-width one. The spec pages keep the look their builder gives them.

| Group | Pages |
|---|---|
| (none) | Overview |
| Session | Live, Session history |
| Analysis | Memory, Tools and skills, Files, Projects, Rules, Settings, Data health |
| Insight | Insights, Evolution |
| at the bottom | Spec |

The column is drawn as a tree, as in a file manager, so that the two levels are told apart at a glance. The first level, which is Overview, the groups, and Spec, is set large and bold with a sign in front: a folder for a group and a sheet for a page. A group also has a band behind its name. The pages of a group are set smaller, one step to the right, and hang on a line that comes down from the folder and ends at the last page. Each page is a key, and the key of the open page is pressed in ([ui](../../../design/ui-design.md#dsgn-e--the-left-column) DSGN-E). A group cannot be folded, because all pages fit into the window. In a narrow window the column becomes one row, without the lines.

Live has the address `#/live`. Session history keeps `#/sessions`, so that older links go on working. Spec leads to the list of specs and is missing while no project has spec pages. Every text on the board has a contrast of at least 4.5 to 1 with its background. This implements PRD-CQ and PRD-CR.

<a id="dsgn-cp"></a>

### DSGN-CP — How the pages are tested

Until 2026-12-13 no test opened a page. The server's answers were tested and the pages were looked at by hand, so a change could break what a page shows without any test failing. Three kinds of tests now share the work.

| Kind | What it proves | When it runs |
|---|---|---|
| Server tests | The numbers are right for known records | With every change, in CI |
| Browser tests, `tests/browser/` | The page shows those numbers, and each control does what it says | With every change, in CI in a job of its own, where a missing browser is a failure |
| The same pages on a copy of the real data | Every page opens, and the totals at its head equal a plain count in the database | By hand before a release, with `WW_CHECK_DB` |

A browser test starts the real server on a free port with a database, a home folder, and session records of its own, and opens Chromium through Playwright, a library that drives a browser. The expected figures are counted by hand from that data, so a number that is off by one fails. A test also fails on any error in the browser's console and on any request that fails. The live tests change a session's record while the page is open and wait at most five seconds for the page to follow. This implements PRD-CT.

No test touches the developer's own files. `tests/conftest.py` gives each test its own folder of live records, graph, backups, and circuit breaker. Until 2026-12-14 the live records were left out of this: a run of the tests, including the scheduled harness check, marked the developer's open sessions as ended. The board still showed them as running, but a session that waited on a choice lost the choice until its next event.

<a id="dsgn-cs"></a>

### DSGN-CS — What a script ran

Scripts and tests start many short sessions. All figures count them (PRD-GA, ARD-DW): Overview, Session history, search, Insights, Tools and skills, Files, Projects, Memory, Data health and Evolution.

The filter "Only mine" stands with the other filters, is kept in the address, and leaves out what the table below calls a trial or a script's. It is off at first. While it is on, the filter bar says how many sessions it leaves out under the other filters.

On two pages it leaves out more than sessions. Memory leaves out the lessons, notes and summaries that came from them, and the attempts to capture a lesson. Evolution leaves out the uses of a skill in them and their lessons. On Tools and skills, the list of skills never used covers every session on record, whatever the filters say.

The Live board is not a figure: it leaves such sessions out and says under it how many there are, with a button that shows them.

| A session is | When |
|---|---|
| A trial | Its folder is `/tmp`, the system's temporary folder, or below one |
| A script's | Claude Code marks it as started by a program (`entrypoint` is `sdk-cli` on the first and on the last marked line of the transcript), and it holds at most one prompt |
| The user's | In every other case, even when the transcript is gone or the mark cannot be found |

The limit of one prompt is there because another program can pass on what the user says. Two such sessions were in the owner's data on 2026-12-14, one with 4 prompts and one with 64. A session that a script began and the user went on with is the user's, by its last mark. On that day the rule set 47 of 503 sessions apart.

Only the first and the last 64 KB of a transcript are read, and again only after it has grown. The code is `analytics/scripted.py`; memory capture and the outcome summary do not use it (memory-platform DSGN-A). `/api/v2/sessions/live` gives `by_script` for each session. The other endpoints read transcripts only with `mine=true` (`_ran` in `app.py`). Finding the sessions cost about 8 ms for 519 sessions; on 2026-12-26 it cost 10 to 18 ms for the 729 in the owner's database, of which 188 were left out.

This clause covers PRD-FQ, PRD-GA.

<a id="dsgn-dw"></a>

### DSGN-DW — The parts

Identifiers are shared by the whole dashboard and did not change when the documents were split and moved (ARD-DO, ARD-DV). The feature was called `analytics-dashboard` until 2026-12-26, and the code still uses that name. A name such as "analytics-dashboard DSGN-DH" in the code or in another specification is found with this table.

| Part | Requirements | Clauses | Decisions |
|---|---|---|---|
| the entry documents | PRD-A to PRD-F, PRD-CA, PRD-CQ, PRD-CR, PRD-CT, PRD-FM, PRD-FN, PRD-FQ to PRD-FY, PRD-GA, PRD-GB, PRD-GD | DSGN-A to DSGN-E, DSGN-CA, DSGN-CN, DSGN-CP, DSGN-CS, DSGN-DW, DSGN-EE | ARD-A to ARD-F, ARD-N, ARD-CF to ARD-CI, ARD-CL, ARD-CR, ARD-CY, ARD-DL, ARD-DO, ARD-DV, ARD-DW |
| [live sessions](web-dashboard-design-live-sessions.md), with [board](web-dashboard-design-live-board.md), [cards](web-dashboard-design-live-cards.md) and [answers](web-dashboard-design-live-answers.md) | PRD-H, PRD-L, PRD-CB to PRD-CP, PRD-CU, PRD-CV, PRD-CY to PRD-DL, PRD-EL to PRD-EW, PRD-GC, PRD-GE, PRD-GF | DSGN-F, DSGN-J, DSGN-CB to DSGN-CM, DSGN-CQ, DSGN-CR, DSGN-CX, DSGN-CZ to DSGN-DL, DSGN-EF, DSGN-EG | ARD-G, ARD-J, ARD-CA to ARD-CE, ARD-CJ, ARD-CK, ARD-CN, ARD-CQ, ARD-CT to ARD-CX, ARD-CZ to ARD-DF, ARD-DH, ARD-DM, ARD-DX to ARD-DZ |
| [session history](web-dashboard-design-session-history.md), with [an opened session](web-dashboard-design-session-page.md) and [search](web-dashboard-design-session-search.md) | PRD-G, PRD-I, PRD-J, PRD-K, PRD-M, PRD-DN to PRD-DU, PRD-DY to PRD-EA, PRD-EX to PRD-FF, PRD-FZ | DSGN-G, DSGN-H, DSGN-I, DSGN-K, DSGN-L, DSGN-CY, DSGN-DM to DSGN-DR, DSGN-DV, DSGN-DX, DSGN-DY | ARD-H, ARD-I, ARD-K to ARD-M, ARD-CP, ARD-DI to ARD-DK, ARD-DN, ARD-DP |
| [usage and graphs](web-dashboard-design-usage-graphs.md), with [pages](web-dashboard-design-usage-pages.md) and [usage by period](web-dashboard-design-usage-periods.md) | PRD-CS, PRD-CW, PRD-CX, PRD-DM, PRD-DV to PRD-DX, PRD-FG to PRD-FL, PRD-FO, PRD-FP, PRD-GM | DSGN-CO, DSGN-CT to DSGN-CW, DSGN-DS to DSGN-DU, DSGN-EM | ARD-CM, ARD-CS, ARD-DG |
| [sessions of OpenCode](web-dashboard-design-live-opencode.md), on the Live page | PRD-GG to PRD-GL | DSGN-EH to DSGN-EL | ARD-EA to ARD-EC |
| the sub-feature [terminal-dashboard](../../terminal-dashboard/design/terminal-dashboard-design.md) | PRD-EB to PRD-EK | DSGN-EA to DSGN-ED | ARD-DQ to ARD-DU |

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether the dashboard should ever be reachable from another machine, and with what login | 人决定 | ARD-N |
| Where cost and token figures should come from | AI 查完人决定 | QUES-C; the analytics listener's QUES-H |
| How to keep other websites from reading session data (Host and Origin checks) | AI 查完人决定 | QUES-G, QUES-H; built as proposed there |
| Whether the page should offer approve, reject, snapshot, and circuit actions | 人决定 | ARD-CR |

## Testing Decisions

Every function of every page is tested in a real browser against known data (ARD-CH, [DSGN-CP](#dsgn-cp)). The server is also tested in process with FastAPI's test client against a shared in-memory SQLite database that the test fixtures fill with sample rows. A sweep calls every read endpoint whose path has no parameter. The graph, evolution, and memory endpoints read files under the real home folder (`~/.ww`), which the tests do not redirect. Another sweep calls every read endpoint on a new database and an empty home folder. The cases are in the [test plan](../test-plan/web-dashboard-test-plan.md).

## Out of Scope

Session recording and import, and the memory graph's own logic, are specified elsewhere, as listed in the [PRD](../prd/web-dashboard-prd.md#out-of-scope).

## Further Notes

The `dashboard` skill in walter-worker's `skills/` folder tells agents how to use the commands of DSGN-A.

## Alternatives Considered

A server-rendered page per view was rejected in favor of one static page over a JSON interface, which keeps the server small and lets the same interface serve tests. Requiring a login was rejected for the loopback-only default; a password can be set, and has to be set when the server listens beyond loopback (ARD-N).

## Drawbacks

The interface has 49 endpoints in two families: 34 under `/api/v2/` and 15 older ones beside them (ARD-DL). The page reads everything through the server, so nothing works when the server is stopped.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Prompts become visible to others on the network | Loopback by default; beyond it the server needs a password (DSGN-A, ARD-N). The password travels over plain HTTP, so someone who can read the network's traffic can read it |
| A spec page from a branch carries a script that reads sessions or sends a write | The server gives every spec page an origin of its own, which gets no data and no write (DSGN-CK) |
| Another website triggers a write | The required header (DSGN-D), which works only while the other site's origin differs from the dashboard's |
| DNS rebinding: a foreign site makes the browser treat it as the dashboard's origin, then reads every endpoint, full prompts and the last words of running sessions included, and sends the header on writes | A password stops it. Without one the server answers only local names (DSGN-A) |
| Another website reads the overview through the WebSocket | The server offers no WebSocket (DSGN-C) |
| A figure misleads | Not mitigated where data is missing (QUES-C) |

<a id="dsgn-ee"></a>

### DSGN-EE — One page for all switches

The page Settings has every switch, beside every other setting. What it shows, what it changes, who may change it and what it asks first are in [core-cli DSGN-W and DSGN-X](../../../../core-cli/design/core-cli-design-settings-page.md#dsgn-w). It took in the page Flags; the address `#/flags` leads to it.

What is on or off, and where each is kept:

| Switch | Kept in | Its command |
|---|---|---|
| The edit gate (`hooks.feature_gate`), old notes at the start (`memory.feature_notes`), notes taken from a session (`memory.capture`), the handoff written at the end (`hooks.auto_handoff`), being told of the other sessions in the checkout (`hooks.peers`), desktop notices (`hooks.notify`), the pull request in the status bar (`statusline.github`), and every other setting | `~/.ww/walter-worker.json` | `ww config set` |
| The behaviors of `flags.py` and the installed skills | `~/.ww/flags.json` | `ww flag on` and `off` |
| OpenCode | `opencode.enabled` in `~/.ww/coworker.yaml` | `setup/opencode-cursor.sh install` |
| The status line | `statusLine` in Claude Code's `settings.json` | `ww statusline on` and `off` |

A switch calls the function its command calls, so it changes the same place, after a backup where the command makes one. Nothing is stored twice. A file that cannot be read is never replaced; the page says what is wrong with it.

**What the page says of a switch.** It shows what holds for this machine and which file or variable said so. It names every checkout of the catalog's projects where something else holds: in the project's own `walter-worker.json`, for the settings a project may set; and in the project's `.claude/settings.json` or `settings.local.json`, for the status line and for a variable under `env`, which reaches the hooks before any file is read. A setting in a project's file that a project may not set, and a variable whose value the setting cannot take, are named above the settings. What is wrong in `coworker.yaml` is said by field or line, without its text, because keys can stand there. When a variable decides for the whole machine, or the user has a status line of their own, the switch cannot be pressed and the page says why (`switches.py`).

A feature gets a switch when it costs money, sends content out, or interrupts the user. Three such features had no switch and got one on 2026-12-26, all on by default: `memory.capture`, `hooks.auto_handoff` and `hooks.peers`. Only the user's own file may set them.

The dashboard in the terminal has the same page (`tui/pages.py`).

The PR mode is shown, for the machine, each repository and each running session, and not switched there: only the user's typed `/pr-mode` changes it (feature-system DSGN-R). This clause covers PRD-GB.

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | Bound to a non-loopback host, anyone who can reach the port could read full prompts. Refuse non-loopback binds, or add a token? | Decided: beyond loopback a password is required (ARD-N). | cicidi | no |
| QUES-B | The older skill-detail endpoint requires the tool to be `Skill` and equal to the name at once, so with a name it matches nothing. The skill-timeline endpoint filters on the tool equal to the skill name, so it returns nothing for real skills. Both ignore `days`. The page calls skill-detail. Fix the queries? | Closed 2026-12-14: both read the name from the call's arguments. No page called them, and both were removed on 2026-12-25 (ARD-DL). Found in `queries.py:382-410` at `a0f4ce0` and by the 2026-11-24 review (W6). | cicidi | no |
| QUES-C | Token and cost figures are never filled, and duration only for hook-imported sessions, yet the page shows them as zero, which violates PRD-E. The `cost` column is an integer, so fractional dollars would be cut. Show missing figures as missing, store cost as a decimal number, and fill both from the importer? | Closed 2026-12-14: the importer fills them where the agent reports them, fractions are kept, and the pages keep missing apart from zero (DSGN-E). Found in the code at `a0f4ce0` and by the 2026-11-24 review (I3). | cicidi | no |
| QUES-D | Negative `limit` values reach the database unchecked, and `LIMIT -1` returns every row. Validate them? | Closed 2026-12-14: a limit below 1 gets 422. Found in the code at `a0f4ce0`. | cicidi | no |
| QUES-E | The `dashboard` skill documents options the command does not have. Update the skill? | Closed 2026-12-14: the skill names the commands there are. Found in `skills/dashboard/SKILL.md` at `a0f4ce0`. | cicidi | no |
| QUES-F | The page cannot approve or reject a proposed skill, refresh the memory snapshot, or reset the circuit breaker, although PRD-D and the user stories expect it. The approve and reject functions have no control, the Memory Control page has no way in, and its refresh button posts to a wrong URL (405). Wire these into the page, or drop them from the requirements? | Answered by the owner on 2026-12-14: approve and reject stay on the Evolution page; the other two get no control and leave PRD-D (ARD-CR). | cicidi | no |
| QUES-G | The server checks no `Host` header, so a DNS rebinding attack lets a foreign page read every endpoint, confidential prompts included, and send the write header. Add a host allow-list, for example Starlette's `TrustedHostMiddleware` limited to `localhost` and `127.0.0.1`? | Closed 2026-12-14: without a password only local names are answered (DSGN-A). Found in `app.py` at `a0f4ce0`; a request with `Host: evil.example:8080` gets 200 on reads and writes (2026-11-24 review, I1). | cicidi | no |
| QUES-H | The WebSocket at `/ws` accepts any `Origin`, so any website can read the overview with recent session details. Check `Origin`, or remove `/ws`, which the page does not use? | Closed 2026-12-14: `/ws` is removed. Found in `app.py:378-387` at `a0f4ce0`; a connection with `Origin: http://evil.example` received the overview (2026-11-24 review, I2). | cicidi | no |
| QUES-I | The activity chart shows the 14 most recent days that have sessions, not the last 14 calendar days. Are calendar days intended? | Closed 2026-12-14: yes. The Overview shows calendar days, with 0 for a day without sessions. Found in `queries.py:139-142` at `a0f4ce0`, in the older overview endpoint, which no page read and which was removed on 2026-12-25 (ARD-DL). | cicidi | no |
| QUES-J | Approve answers 404 "not found" when the item exists but fails the safety check, and it marks the item rejected. Return a distinct error that says the check failed? | Closed 2026-12-14: 409 with the reasons. Found in `memory/pending.py` and `app.py` at `a0f4ce0`. | cicidi | no |
| QUES-P | This design was read at `a0f4ce0`; login and front-end files changed by `a9ea197`. Refresh it? | Answered: DSGN-A, DSGN-B, DSGN-D, and the login were read again at `ac18924`. | cicidi | no |
| QUES-CF | The parts of tracker ticket 30, in the block `BA`, are not committed. Which lands first? | Closed: either; the identifiers do not clash. | cicidi | no |
| QUES-CI | Should the board and the history tell test sessions apart, such as those started by a script in a temporary folder? | Changed by the owner on 2026-12-26: they count in all figures and in the memory; "Only mine" leaves them out (ARD-DW). Before: Yes: left out until asked for, on the board, in the history, and in the figures (DSGN-CS). No lessons are captured from them either ([memory platform, DSGN-A](../../../../memory-platform/design/memory-platform-design.md)). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CJ | Should the Overview refresh itself, as PRD-F asks? | Closed 2026-12-14: built as PRD-F asks, once a minute (DSGN-B). | cicidi | no |
| QUES-K | The status line script is outside walter-worker. Who writes the snapshot of its fields? | Answered by the owner on 2026-12-14: the figures go to the dashboard in real time (ARD-CN). The owner's script hands them to `status_line.py` (DSGN-CX). | cicidi | no |
| QUES-O | After how long without a hook event is a state shown as unknown, and how often does the page refresh states? | Answered: after 30 minutes, and every three seconds (DSGN-CB, DSGN-CC). | cicidi | no |
| QUES-Q | The status line and the database can give different costs for one session. Which does the page show? | Answered by the owner on 2026-12-14: the status line's; the database's is the older one (ARD-CN). | cicidi | no |
| QUES-CA | Does the spec a session edited last name its feature, before the folder's marker? | Yes (DSGN-CH). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CB | Are the words that make a session ready the right ones? | Yes, until a wrong one is seen (DSGN-CD). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CC | Should the context share count to the point of compaction, not to the full window? | No, as in the status line (DSGN-CG). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-CD | How large is the context window of models other than Opus 5 and Fable 5? | Closed 2026-12-14: the status line gives the window of every model (DSGN-CX). UNKNOWN only for a session without its figures; tokens are shown there (DSGN-CG). | cicidi | no |
| QUES-CE | Does the spec standard take the status line and the Result column of DSGN-CL? | Closed 2026-12-14: the standard has both (`skills/spec-organize/SPEC-STANDARD.md` in `the-super-lab`, its ARD-CY), and `spec-write`, `implement`, and `auto-tdd` follow it. Every form it names was read right by the dashboard. | cicidi | no |
| QUES-CH | Should the line count of the rule files include the files in the folders above the checkout, which Claude Code also loads? | Answered by the owner on 2026-12-14: only the `CLAUDE.local.md` of the checkout counts (ARD-CQ). | cicidi | no |
| QUES-CK | Is the glide of DSGN-DA right: 1.4 s, an arc, three fading outlines? | Yes, the owner, 2026-12-26. Built so in PR #124 by the AI's choice. | cicidi | no |
| QUES-CL | Does the file panel of DSGN-CR come in the right way? The owner said "from left to right"; it drifts in from the right edge. | Yes, it stays: the owner, 2026-12-26. Built so by the AI's reading (ARD-DA). | cicidi | no |
| QUES-CM | Should the card read a dialog from the pane's screen, as DSGN-DF does, rather than from the hooks only? | Yes, the owner, 2026-12-26. Yes, by the AI's choice: a permission prompt is in no hook. | cicidi | no |
| QUES-L | Is an outcome summary generated automatically when a session ends, or only on request? | Answered by the owner on 2026-12-14: automatically, then by DeepSeek (ARD-CP, DSGN-CY). Since 2026-12-16 Claude Haiku writes it, and DeepSeek only when the user allowed it as a fallback (memory-platform ARD-J). | cicidi | no |
| QUES-M | Does Regenerate also store knowledge cards, as `summarize_session` does today? | No (DSGN-H). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-N | Is the outcome summary written as bullets or as a paragraph, and in which language? | Decided: one paragraph of 100 to 200 characters (ARD-L), in the language of the prompts (ARD-CP). | cicidi | no |
| QUES-R | The summary prompt keeps only a session's first 12,000 characters. How are long sessions summarised? | Answered: prompts and each reply's first sentence are sent; tool calls are not (ARD-K). | cicidi | no |
| QUES-S | When the user accepts an offered method, what does the page do? | Answered by the owner on 2026-12-14: it goes to the proposed skills that wait for approval (ARD-CP, DSGN-L). | cicidi | no |
| QUES-CN | Is `coworker analytics search` the right name for the search command (DSGN-DR)? | Answered by the owner on 2026-12-25: no, the command is `ww search` (ARD-DK). | cicidi | no |
| QUES-CO | Should the first version of the session search have a full-text index? Reading every message answers in 7 to 13 ms on the owner's database; an index would answer in under 1 ms and give a score for the order, at 50 MB and with the costs DSGN-DN lists. | Answered by the owner on 2026-12-25: no index (ARD-DN). One can be added later behind the same command. | cicidi | no |
| QUES-CP | Should a session's opening note send Claude to the session search, beside or instead of the memory search? | Answered by the owner on 2026-12-25: the note names `ww search` (ARD-DN, DSGN-DV). The memory search was removed from it the same day. | cicidi | no |
| QUES-CQ | Must all terms of a query stand in one message, or may they be spread over a session (DSGN-DP)? | Answered by the owner on 2026-12-25: one message (ARD-DN). | cicidi | no |
| QUES-CR | Is redaction by fixed patterns enough for text of other sessions that Claude reads through `ww search` (DSGN-DO)? | Answered by the owner on 2026-12-25: yes for the first version (ARD-DN). It is what the handoff and the outcome summary use. | cicidi | no |
| QUES-CW | Codex 0.180.0 runs all sessions in a background server, so the Live page cannot tell the window of a session. May walter-worker find it by the title of the window, which needs `terminal_title = ["thread-id"]` in the user's own Codex settings? | Answered by the owner on 2026-12-28: yes, by the title (ARD-DZ). | cicidi | no |
| QUES-CG | Should the import read the transcripts of subagents, so that their tool calls and skills count? | Answered by the owner on 2026-12-14: yes (ARD-CS; analytics listener, DSGN-C). On the data of that day it raises the tool calls from 56,036 to 80,725 and the tokens written from 18.7 to 38.3 million. The tokens of a sub-agent stand under the model that wrote them. | cicidi | no |
| QUES-CS | Do the usage table and the two graphs show what the owner used in the older skill-factory dashboard (DSGN-DS, DSGN-DT)? | UNKNOWN: that dashboard is not on this machine. A first version stands, built from the words of the owner's list. | cicidi | no |
| QUES-CT | Should a session that runs over several days count as active on each day it did something (DSGN-DS)? | Yes, by the AI's choice: otherwise today's work in a session begun yesterday would not show. | cicidi | no |
| QUES-CX | cicidi/walter-worker#273 says that a waiting session of OpenCode is shown and not answered, as for Codex at that time. Since then Codex is answered from its card (cicidi/walter-worker#275), and a trial showed that an answer can reach exactly one request of OpenCode. Shall the card answer? | Answered by the owner on 2026-12-28: yes, with allow or refuse (ARD-EB). | cicidi | no |
| QUES-CY | Shall the card of an OpenCode session offer "Allow always"? | No (ARD-EB). The owner was asked about allow or refuse. In OpenCode "always" holds for every session of the process until it ends, and for an edit it allows every file. | cicidi | no |
| QUES-CZ | A session of OpenCode that was left with `/new` runs on without a window. Shall its card stay? | Settled as recommended: it stays while the session works or waits. At rest it is written as ended when another session of the window gets a prompt; otherwise each `/new` leaves one more idle card (DSGN-EI). | cicidi | no |

## Reversibility

Stopping the server ends all access. The write actions change skill status and pending items. A skill status can be set back from the page. In the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md), a pending skill can be marked rejected with `ww skill reject`. Whether a promoted skill can be taken back by a command is UNKNOWN.

## Terms

| Term | Meaning |
|---|---|
| Loopback address | `127.0.0.1`, reachable only from the same machine |
| Endpoint | One URL path and method the server answers |
| 403, 404, 422, 500 | HTTP status codes: refused, not found, invalid input, server error |
| WebSocket | A connection that stays open so the server can answer repeated requests quickly |
| DNS rebinding | An attack in which a foreign website changes what its domain name points to, so the browser sends that site's requests to the dashboard and treats the answers as same-origin |
| Circuit breaker | A counter in `~/.ww/safety/circuit_state.json` that allows at most three skill proposals per 24-hour window; resetting it sets the count to zero |
| Memory snapshot | The block of the current project's memories that the memory platform writes between markers in `~/CLAUDE.local.md`, so the next session starts with them |
| Memory loop | The memory platform's process that, at the end of each session, extracts lessons and candidate skills and stages the skills in `~/.ww/pending/skills/` for approval |
| Knowledge cards | Entries in the analytics database's `knowledge` table that `ww knowledge` derives from recorded sessions |
| Hook directories | The per-session folders under `~/.ww/analytics/sessions/` that the analytics listener's hook scripts write while a session runs |
| Full-text index | A table that lists, for each piece of text, the rows that hold it, so that a search does not read every row (DSGN-DN) |
| Trigram | A run of three characters. A full-text index can cut text into trigrams, so that it needs no spaces between words (DSGN-DN) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0` with the 13 required sections; gaps recorded as QUES-A to QUES-E (ARD-A, ARD-D) |
| 0.3 | 2026-11-24 | Review fixes: the page's reachable writes, polling refresh, the 14-day rule, zero for missing figures, public `/docs`, `/redoc`, and `/openapi.json`, and write error cases corrected; PRD-G anchored; terms defined; memory platform linked; QUES-F to QUES-J added, QUES-G and QUES-H blocking (ARD-E, ARD-F) |
| 0.4 | 2026-12-12 | Session page part linked (DSGN-F to DSGN-L); QUES-K to QUES-S added, QUES-K blocking (ARD-G to ARD-M) |
| 0.5 | 2026-12-13 | Linked the part on live sessions; QUES-O answered; QUES-CA to QUES-CG added |
| 0.6 | 2026-12-13 | Review fixes: pages, write actions, and login described as they are now; QUES-A, QUES-P, and QUES-R closed; QUES-CH to QUES-CJ added (ARD-N, ARD-CH) |
| 0.7 | 2026-12-14 | DSGN-C lists the endpoints of today; port, filters, and the facts of DSGN-E corrected from the code and the database |
| 0.8 | 2026-12-14 | Read against the code at `422f3af`: QUES-B, D, E, G, H, and J settled; no WebSocket, local names only without a password |
| 0.9 | 2026-12-14 | DSGN-C says which messages are prompts |
| 0.10 | 2026-12-14 | DSGN-C: a model's name sent by a launcher is no prompt |
| 0.11 | 2026-12-14 | DSGN-B: lists of sessions show the session's name |
| 0.12 | 2026-12-14 | DSGN-B and DSGN-C: the Session history reaches every session |
| 0.13 | 2026-12-14 | The summary endpoint added; QUES-M and QUES-N carry a proposal |
| 0.14 | 2026-12-14 | DSGN-B: the Overview refreshes itself, which closes the gap of QUES-CJ |
| 0.15 | 2026-12-14 | DSGN-E: what a dash and a 0 mean on each page; QUES-C closed |
| 0.16 | 2026-12-14 | `scripted` added to the session list; QUES-CI points to what was built |
| 0.17 | 2026-12-14 | DSGN-C: `/api/v2/tools/sessions`; the filters leave out what a script ran |
| 0.18 | 2026-12-14 | QUES-CI: capture leaves such sessions out too |
| 0.19 | 2026-12-14 | The endpoint for what the graph holds on a question |
| 0.20 | 2026-12-14 | Data health: the last 30 days, the user's sessions; the median time of a tool |
| 0.21 | 2026-12-14 | Tokens and cost stand under the model that gave the reply |
| 0.22 | 2026-12-14 | QUES-CG carries a proposal |
| 0.23 | 2026-12-14 | The owner's answers to QUES-F, K, L, N, Q, S, CG, and CH; the endpoint for an accepted offer |
| 0.24 | 2026-12-15 | The live cards part is linked; QUES-CK added |
| 0.25 | 2026-12-16 | The live answers part is linked; QUES-CM added |
| 0.26 | 2026-12-16 | The Flags page and its two endpoints (SDD ARD-DF) |
| 0.27 | 2026-12-25 | QUES-CG: the tokens of a sub-agent stand under its own model; QUES-CE closed |
| 0.28 | 2026-12-25 | Open Questions: six settled ones are marked closed; five wait for the owner's word |
| 0.29 | 2026-12-25 | DSGN-E: the Overview too says how many sessions its tokens and cost come from |
| 0.30 | 2026-12-25 | The session search part is linked; QUES-CN to QUES-CR and two terms added |
| 0.31 | 2026-12-25 | The 35 older endpoints no page calls are removed (ARD-DL) |
| 0.32 | 2026-12-25 | The part on usage by period and two graphs is linked; three routes in DSGN-C; QUES-CS and QUES-CT |
| 0.33 | 2026-12-25 | QUES-CO to QUES-CR are answered (ARD-DN); DSGN-DV is in the session search part |
| 0.34 | 2026-12-26 | Three sub-features (ARD-DO): DSGN-DW says where each identifier is; DSGN-CA, DSGN-CN, DSGN-CP and DSGN-CS came from the part on live sessions; the open questions of a sub-feature moved to its design |
| 0.35 | 2026-12-26 | The part on the terminal is linked; QUES-CU and QUES-CV |
| 0.36 | 2026-12-26 | QUES-CU and QUES-CV are answered (ARD-DR) |
| 0.37 | 2026-12-26 | Moved from `docs/features/analytics-dashboard/`; the former sub-features are parts, and the terminal is a sub-feature of `ui` (ARD-DV); the open questions of the parts are here |
| 0.38 | 2026-12-26 | DSGN-DW: PRD-EI to PRD-EK, ARD-DS to ARD-DU |
| 0.39 | 2026-12-26 | The clauses name the new requirements PRD-EX to PRD-FY; DSGN-B, DSGN-CS and the limit of the list say what is built |
| 0.40 | 2026-12-26 | DSGN-B: the reason and the button on the Live page and the search (PRD-FW); DSGN-E: every page with a total (PRD-FN); DSGN-CS: totals count what a script ran; the filter "Only mine" (ARD-DW); DSGN-EE added: one page for all switches (PRD-GB); QUES-CI, QUES-CK, QUES-CL, QUES-CM answered by the owner |
| 0.41 | 2026-12-26 | DSGN-CS: where the code is, and what does not ask it |
| 0.42 | 2026-12-26 | From the backfill of 2026-12-12: DSGN-A says when an address is locked out (PRD-GD) |
| 0.43 | 2026-12-26 | As built (IMPL-EH): DSGN-B, which filters stand above which page; DSGN-C, `mine` and `left_out`; DSGN-CS, what "Only mine" leaves out and when transcripts are read |
| 0.44 | 2026-12-26 | DSGN-B as built: times stand still, the reason when no answer comes; DSGN-EE as built: which switches, where each is kept, what a project changes, the three new ones; the endpoint of the other switches in DSGN-D |
| 0.45 | 2026-12-26 | `POST /api/evolution/approve/{id}` refuses an item that was rejected (core-cli QUES-Q) |
| 0.46 | 2026-12-26 | `/api/v2/rules` answers 409 with the reason when the rules file is wrong (feature-system IMPL-U) |
| 0.47 | 2026-12-27 | The endpoint of the flags names a flags file that cannot be read, and answers 409 to a switch (feature-system DSGN-J) |
| 0.48 | 2026-12-27 | `/api/v2/look`; the pages of the left column are keys (ui DSGN-D, DSGN-E) |
| 0.48.1 | 2026-12-27 | QUES-L: Claude Haiku writes the summary since memory-platform ARD-J |
| 0.48.2 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.48.3 | 2026-12-27 | DSGN-C: `flags` and `health` stand once; 46 endpoints counted in the code; DSGN-DW places PRD-FM and PRD-GD |
| 0.49.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.50.0 | 2026-12-27 | DSGN-C: the notes endpoint; DSGN-E: active time is counted one way |
| 0.51.0 | 2026-12-28 | DSGN-C: the endpoint that completes a typed text; DSGN-DW places PRD-GE and ARD-DX |
| 0.52.0 | 2026-12-28 | DSGN-C: the note of a stopped turn and a message of another session are no prompts |
| 0.53.0 | 2026-12-28 | DSGN-DW places PRD-GF, DSGN-EG, ARD-DY and ARD-DZ; QUES-CW, the window of a session in Codex 0.180.0 |
| 0.53.1 | 2026-12-28 | DSGN-DW places ARD-DZ in the table too |
| 0.54.0 | 2026-12-28 | DSGN-C: the endpoint of Claude Code's own memory; DSGN-DW places PRD-GM and DSGN-EM |
| 0.55.0 | 2026-12-28 | DSGN-A: 503 while the password cannot be read; the start asks the setting; without a password only the loopback address answers (from IMPL-U of cicidi/walter-worker#302) |
| 0.55.1 | 2026-12-28 | DSGN-A after a review: one read of the password at a time |
| 0.56.0 | 2026-12-28 | DSGN-EE: the switch `statusline.github` |
| 0.56.1 | 2026-12-28 | The left column without a fixed number of pages |
| 0.56.2 | 2026-12-28 | DSGN-EE names the planned page Settings (core-cli ARD-R) |
| 0.57.0 | 2026-12-28 | DSGN-DW places the part on sessions of OpenCode; QUES-CX, QUES-CY and QUES-CZ (cicidi/walter-worker#273) |
| 0.57.1 | 2026-12-28 | QUES-CX, QUES-CY and QUES-CZ answered; DSGN-DW places ARD-EB and ARD-EC |
| 0.58.0 | 2026-12-28 | DSGN-B, DSGN-CN: the page Settings; DSGN-EE: what it leaves to the page Flags, and what that page says of wrong values (core-cli IMPL-V, cicidi/walter-worker#302) |
| 0.59.0 | 2026-12-28 | DSGN-EE: the page Settings took in the page Flags; its three endpoints are gone (core-cli IMPL-X, cicidi/walter-worker#302) |
