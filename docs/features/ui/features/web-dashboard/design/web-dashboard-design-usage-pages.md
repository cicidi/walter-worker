---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Design: tools, memory, evolution and knowledge

This document is a part of the [web dashboard design](web-dashboard-design.md) and of the [usage graphs design](web-dashboard-design-usage-graphs.md). It says what the pages Tools and skills, Files, Memory and Evolution count, and how the knowledge graph is drawn. The requirements are PRD-CS, PRD-CW, PRD-CX, PRD-DM and PRD-GM in the [PRD](../prd/web-dashboard-prd-usage-graphs.md).

## DSGN-CO — The Tools and skills page

The page has three parts, in this order: skills, MCP servers, and the built-in tools. MCP servers are programs that give the agent further tools.

A skill is used in two ways. The agent loads it through the Skill tool, which the database holds as a tool call. Or the user types its name as a command, such as `/spec-write`, which the database holds as a message and not as a call. The page adds the two and shows each on its own. A typed command counts as a skill when it is installed in `~/.claude/skills`, was loaded through the tool at some time, or belongs to a plugin. Commands of Claude Code itself, such as `/clear`, are left out.

After Last used, a small wave shows each skill's uses in each 7 days of the last 13 weeks, the latest at the right, and sorts by the last 4 (PRD-DM, ARD-DG).

Under the table the page names the installed skills that no session on record ever used, whatever the filters say. They are the ones to remove, or to remember. On 2026-12-14 there were 18 of them.

A call whose time is 0 ms has no recorded time (the importer writes 0 for a missing one), so the median time leaves it out. Tools that Cursor calls `MCP:search_code` are listed under MCP, as "server not recorded".

A session that continues another one holds a copy of it. No copy is stored, so every figure counts it once (below). What a subagent loads or calls counts in the session that started it (QUES-CG), and the timeline of a session marks it. A retry is counted within one agent, since several can work at the same time. On 2026-12-13 the counts were compared with the transcripts by the identifier of each call: every load in a main transcript was in the database, except one made while the comparison ran. This implements PRD-CS.

**The Files page** folds the files into project, folder, and file. An agent can also read a folder, and that folder then has a row of its own in the database. It still opens as a folder: until 2026-12-14 such a row closed everything below it, and the three projects with the most activity could not be opened.

**Copies.** When a session goes on under a new id, which Claude Code calls a fork, it writes the old lines into the new record. A call and an answer keep their id and their time, and a message its time and its text. Two rows are the same one when all of these agree. The id alone is not enough: some models number their calls anew in each session, and `Bash_64` appeared in two sessions that had nothing to do with each other. The importer (`copies.py`) stores no copy, whichever file it reads first. The original is found in this order:

1. The new record names the session it was forked from, in a line of the type `derived-from`. The importer keeps the names in `sessions.forked_from`.
2. Without such a line, which older versions of Claude Code did not write, the session with the earlier start has the original.
3. A copy often begins with the very first line, and then both have the same start. The session that was stored first keeps the rows: the hook had stored it before the copy was made. Where both are stored already, `ww analytics repair` takes the one that ended first, since the work went on in the other.

When the copy was stored first, its rows are deleted when the original comes, and the figures of both sessions are calculated again. The page of a fork shows what happened in it, and it starts with its own first line; what came before is on the page of the first session. A fork that was opened and left without a word is not stored.

The cost comes from the status line, where Claude Code goes on counting. This was seen on 2026-12-26 in two forks, whose figure began with that of the first session. So a fork's own cost is its last figure less what it started with. What it started with is the smaller of two figures: the first one shown for the fork, which the status line hook keeps as `first`, and the last one of the first session. A fork whose last figure is below that amount began again from zero and keeps its figure. The Live page shows the figure of the status line as it is.

`ww analytics repair` corrects what was stored before. On a copy of the owner's database on 2026-12-26 it removed 104 calls, 110 answers and 267 messages that were stored twice. It also removed two sessions that old hooks had written beside the same sessions of OpenCode; these two named neither the agent nor a start, and all their calls were in the OpenCode session.

This clause covers PRD-FG, PRD-FH, PRD-FI.

## DSGN-CT — What the Memory page judges

A verdict on the Memory page, which the Overview repeats when it is bad, must say how things stand now. Four of them did not (found 2026-12-14):

- **Capture.** The page gave the share of failed attempts of all time: 133 of 462, or 29%. A failed attempt is tried again, and all 14 sessions with a failed attempt got through later (`~/.ww/memory/audit.log`). The verdict now counts the sessions where every attempt failed. The attempts and the day of the last failure stay in the Capture section.
- **Handing over.** The page counted the lessons in the memory block of `~/CLAUDE.local.md` and reported 0. Nothing fills that block at session start. A new session gets its notes from `~/.ww/memory/feature-notes/`, through the SessionStart hook ([memory platform, DSGN-E](../../../../memory-platform/design/memory-platform-design.md)). The page now lists every active feature with the number of notes its sessions are given, five at most, and says why a feature has none: it names no project to search, nothing was saved yet, or nothing matched. The old block is mentioned only when it holds something.
- **Session summaries.** The page said that 28 sessions have a summary, and each of these sessions said "No summary yet". The 28 rows are notes for later sessions, which `ww knowledge summarize` wrote on 2026-07-26 (UTC) into the same table. A summary is now the one a session's row shows ([session page](web-dashboard-design-session-page.md), DSGN-G), and the notes are counted separately. Sessions from before 2026-12-14 have one only when it was asked for (DSGN-CY), so a low number is not a fault, and the Overview does not report it. The list of fields is gone: no code writes five of the nine. Data quality counts the same way.
- **The total of sessions.** One sentence counted 82 of 598 sessions, the next 33 of 458: the first included sessions that a script ran (DSGN-CS), and 7 sessions that are not in the database. Every figure on the page now counts the same sessions: all of them, or with "Only mine" the user's own. The bars at the top compare sessions only: recorded, produced lessons, looked memory up. The number of stored lessons, 2,735, used to stand among them and was the longest bar; the scale was a square root to make room for it, and is plain now.

This implements PRD-B.

This clause covers PRD-FO, PRD-FP.

## DSGN-CU — What the Evolution page counts

The page answers whether the skills that agents wrote are of use. Until 2026-12-14 four of its figures said something else:

| Figure | Was | Is |
|---|---|---|
| Sessions that reused one | Sessions that loaded any skill: 29% | Sessions that used a skill an agent wrote (`skill_reuse_rate`): 0.8% |
| Evolution score | 5 points for each active skill, used or not: 76 | 5 points for each active skill that a session used, and up to 40 for the reuse rate: 5 |
| Uses, last used | Written once in `usage.json` when the skill was made | Read from the recorded sessions: loads through the Skill tool and typed commands |
| Drafts awaiting review | Every draft on the disk: 202 | Those without a decision: 135. The 67 that expired after 30 days are folded below them |

A skill an agent wrote lies in `~/.ww/skills`, which no Claude Code session reads. The page says for each skill whether it is also in `~/.claude/skills` or `~/.claude/commands`. On 2026-12-14, 12 of the 13 active ones were in neither, so no session could use them. Approving a draft writes a command that gives a session the description of the draft, which is all a draft holds ([core CLI](../../../../core-cli/design/core-cli-design.md)); the page says so.

The bars of every page take the color of their tone again: green, red, and yellow had been lost under a later rule of the style sheet. This implements PRD-B.

This clause covers PRD-FJ, PRD-FK.

## DSGN-CV — The knowledge graph

`graph.html` draws `GET /api/graph` on a canvas, without a library. The Evolution page opens it in a frame.

| Part | Rule |
|---|---|
| Points | All of them, in space. Dragging turns the picture, the wheel zooms. Points of one group start side by side, linked ones pull together, and after 180 steps the picture rests; from then on it is drawn only when the user moves it |
| Color | By kind: code, document, session, decision, concept. The legend counts each kind, and says which day, repository and commit the code comes from, or that the date is unknown and how to read it again |
| Names | The points with the most links are named. A name that would lie on another is left out; zooming in shows more |
| A click | Dims the rest, and lists the links of the point, the strongest first. Each of them can be clicked in turn. Under the graph are the sessions the point comes from, and each can be opened. Points stored before 2026-12-14 do not name theirs ([memory platform](../../../../memory-platform/design/memory-platform-design.md), DSGN-B) |
| Weak links | Links whose weight fell below 0.3 are hidden until a box is ticked (§7.2); the box appears when there are any |

Names come from documents and sessions, which anyone can have written. They reach the page as text, never as HTML: until 2026-12-14 a name with a tag in it ran in the dashboard. This implements PRD-CW.

This clause covers PRD-FL.

## DSGN-CW — Whether asking memory helps

The owner asked on 2026-07-28 (session `0af535af`, 01:35) to judge the memory by three things: what is found and what is not, the tokens it saves, and the time of a turn by model. The older graph spec (`docs/features/self-evolving-agent/spec/memory-graph-spec.md` at `07fe388`, since deleted) §9 let the model that writes the lessons report this into the table `graph_queries`; nothing ever wrote to it. The figures now come from the calls themselves, so no model judges its own work.

| Figure | Rule |
|---|---|
| A lookup | A call of a memory tool, or a command line that runs `ww memory search` or `query`. A script or a help text that only mentions the command does not count as one: 27 of 177 did not count on 2026-12-14. The rules are in `analytics/lookups.py`, and the Tools page uses them too |
| Found, nothing | Read from the answer. The importer keeps the result of a lookup, up to 30,000 characters, and does not keep the result of any other call that worked. Found means that something came back; nobody judges whether it fitted the question, and the page says so. Where the transcript is gone, the answer is "not recorded" and counts for neither |
| Enough | Something was found, and after it the agent read and searched no file until the user's next prompt |
| No answer | The questions memory had nothing for, with the number of files opened after each and the project searched. A project name without any note is marked: the question was never really asked. All six on 2026-12-14 were of this kind. A row opens its session, over what the knowledge graph holds on the question today (`GET /api/v2/memory/graph-answer?q=`) |
| A turn | A prompt the user wrote and the work until the next one. Gaps over 30 minutes are idle time. Turns without a tool call are left out |
| Tokens of a turn | The sum over the replies in it: written is the output; read is the input with the cache, where the text of the session counts again with every reply. Turns whose replies are not stored are left out. What a sub-agent did counts in the turn it ran in |
| The model of a turn | The one that gave the first reply in it, since a session can change its model; without a stored reply, that of the session |
| With and without a lookup | The median time, tool calls and tokens of both kinds, for each model with five or more turns that asked memory. The page says that the two are different tasks, and that a difference proves nothing |

Sessions a script ran count too (DSGN-CS). In a session, each prompt shows how long it was worked on, by the same rule. `GET /api/v2/memory-roi` gives this under `recall`, and `/api/sessions/{id}/timeline` gives `seconds` with each prompt.

The importer stores one row for each reply in the table `replies`; added up, they give the totals in `session_stats` ([analytics listener](../../../../analytics-listener/design/analytics-listener-design.md), DSGN-C). A turn of Claude Code is cut by the order of the transcript, and one of OpenCode by time, because OpenCode numbers its calls apart from its messages.

Whether the points of the graph answer the question is left to the reader: the search always returns the closest ones. This implements PRD-CX.

<a id="dsgn-em"></a>

## DSGN-EM — Claude Code's own memory

Claude Code keeps notes of its own as files. The dashboard reads them through the code that `ww memory search` uses, `src/ww/memory/claude_memory.py`, each time it is asked. What fits a question, the name of the project and the date are therefore those of [memory platform, DSGN-C](../../../../memory-platform/design/memory-platform-design.md). Nothing is stored and no file is changed.

`GET /api/v2/memory/own?q=&project=&type=&limit=` gives the notes: with `q` those that fit it, the best first; without it all of them, the last changed first. Each has its name, description, type, project, date, file and text, of which at most the first 50,000 characters are read and sent; `cut` says that there is more. The answer also counts the matches by type and by project and names the files that were not read. One request reads each note once, also the one behind the Memory page, which asks for many project names whether they have notes. With `mine=true` a note is left out when it names a session that a script ran. The vector store is not opened, so the notes are shown also when it is missing or in use.

| Where | What is shown |
|---|---|
| "Browse the lessons" on the Memory page | A second list under the lessons, narrowed by the same search field, kind and project. A note has no state, so that choice leaves the list as it is. An opened row gives the file and the whole text |
| A question without an answer (DSGN-CW) | Up to five notes that fit the question today, over the points of the knowledge graph |
| "No notes" beside a project name (DSGN-CW) | Not said when Claude Code keeps notes of that project |

The date is a day in the local time of the machine that has the files, and the page shows it as it comes. A browser in another time zone does not move it.

The notes are private text. The endpoint is a read endpoint like that of the lessons, behind the same password and the same check of the machine's name ([DSGN-A](web-dashboard-design.md)). The page writes names, texts and paths as text and never as HTML (PRD-FV). A link that leads out of the memory folders is not followed but named among the files that were not read: the page can be open on another device, and a link must not decide which files of this machine it shows. When the request for the notes fails, the lessons are still listed, and the page says that the notes are missing. The terminal dashboard shows the same two lists, because it calls the same function (PRD-EC).

This clause covers PRD-GM.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with DSGN-CO and DSGN-CT to DSGN-CW, moved from the part on live sessions of the analytics-dashboard design (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.3 | 2026-12-26 | The clauses name the new requirements PRD-FG to PRD-FP |
| 0.4 | 2026-12-26 | How a copy is told from the original (PRD-FG) |
| 0.5 | 2026-12-26 | DSGN-CO: a copy has the same id and time; both sessions often have the same start, so the fork line decides first; how a fork's cost is told; the figures of `repair` |
| 0.6 | 2026-12-26 | The total of sessions: all, or with "Only mine" the user's own |
| 0.6.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.8.0 | 2026-12-28 | DSGN-EM added: Claude Code's own memory (cicidi/walter-worker#291) |
| 0.8.1 | 2026-12-28 | DSGN-EM: each note read once per request, long notes, links, and a request that fails (cicidi/walter-worker#291) |
