---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Web Dashboard — Design: usage by period, and two graphs

A part of the [web dashboard design](web-dashboard-design.md). This is a part of the [usage graphs design](web-dashboard-design-usage-graphs.md). It designs PRD-DV to PRD-DX of the [PRD](../prd/web-dashboard-prd-usage-graphs.md). Its open questions, QUES-CS and QUES-CT, are in the [entry design](web-dashboard-design-usage-graphs.md#open-questions).

## DSGN-DS — Usage by period

The Overview has a table, "Use by period", with one row for each of four periods and five figures in each row. The page asks `/api/v2/usage` for it. This implements PRD-DV.

The periods:

| Period | What falls in it |
|---|---|
| Today | The calendar day of this machine's clock, from midnight local time |
| 7 days | The last 7 times 24 hours, counted back from now |
| 30 days | The last 30 times 24 hours, counted back from now |
| All time | Everything on record |

The windows of 7 and 30 days are as long as those of the filter bar, but the figures differ from it: the filter bar picks the sessions that began in the window and counts all they did, and this table counts what happened in the window. The few calls recorded without a time count in "All time" only. "Today" is a calendar day, because "the last 24 hours" would mix yesterday evening into it.

The figures:

| Figure | What is counted |
|---|---|
| Active sessions | Sessions that had a prompt or a tool call in the period |
| Prompts | Messages a person typed, by the rule of the Overview: not empty, and not a text that Claude Code itself put into the conversation |
| Tool calls | Every recorded call of a tool |
| Skill uses | A skill loaded by the agent or typed by the user as `/name`, by the rule of the Skills table on the page Tools and skills |
| MCP calls | Tool calls whose tool belongs to an MCP server, by the rule that groups tools by server on that page |

A prompt or a call counts by its own time, not by the time its session began. A session that began 40 days ago and got one prompt this morning therefore counts today. This is why "Active sessions" of all time can be lower than the number of sessions in the Overview's title: the title counts every recorded session, including one with no prompt and no call.

The filters for agent, model and project apply, and so does "Only mine". The time range of the filter bar does not apply: the periods are the range, and the lead of the table says so. When the time range leaves no session, the table is still shown if it has something to count.

## DSGN-DT — Two graphs read from the user's own files

Neither graph is in the analytics database. Each is read from a file of the user when the page asks, so an edit of the file shows at the next load. Nothing is stored and nothing is written.

**The projects.** `/api/v2/projects/graph` reads the project catalog, `~/.ww/project.yaml`. Each project of the catalog is a node. An edge goes from an upstream project to the project that needs it. The catalog can state one dependency from both sides, as "pay is upstream of shop" in the entry of shop and "shop is downstream of pay" in the entry of pay. That counts as one edge. A project is never upstream of itself. A name that an entry gives and the catalog does not hold is a node too, marked as not in the catalog, because the user wrote it. A catalog that cannot be read gives no nodes and a sentence that says so, because "cannot be read" is not "has no dependency". This implements PRD-DW.

**The skills.** `/api/v2/skills/order` reads the skill-order file, the YAML or JSON file that the setting `skills.rules_file` names (DSGN-M of the feature install-and-uninstall). For a skill, that file lists the skills that must have run earlier in the session. An edge goes from each of those to the skill. The file is read as the skill gate reads it, the hook that refuses a skill whose earlier skills have not run. Of two rules for one skill the first counts. The answer names the skills that wait for themselves, and those whose rule is not a list, which the gate skips. Names are compared as the gate compares them: without a leading `/` and without the plugin before the colon. The answer also holds the path of the file, and a sentence when the file cannot be read or parsed; in that case there are no nodes. With no file set the answer holds an empty path. This implements PRD-DX.

Neither route takes the filters: a catalog and a rule file have no time and no agent.

Each of the three routes of this part fails alone: its section then says that it could not load, and the rest of the page is shown.

## DSGN-DU — The drawing

Both graphs use one drawing. It is built from SVG nodes in the page's own script, with no library, and text is set as text, never as markup, as on the rest of the page.

- Nodes stand in columns. A node stands one column to the right of the furthest node it needs, so everything it needs is to its left and arrows point right. The one exception is a circle, described below. The boxes of a column are equally wide, so an arrow that leaves one does not cross its neighbour.
- A node with no edge is not drawn. The Projects page names those in a sentence under the drawing.
- An arrow that passes a column would run behind the boxes there. It runs between two rows instead, so it can be seen.
- When nodes need each other in a circle, the arrow that closes the circle is left out when the columns are worked out. It is drawn back to the left, dashed and red, and a sentence names its two ends. For skills that sentence matters: the gate lets none of them run until the user types one.
- A box shows the name, cut at the width of about 24 letters with the whole name as its tooltip. Under the name of a project stands its number of recorded sessions under the current filters, or its team when it has none, or "not in the catalog". Under the name of a skill stands its number of uses; a skill never used shows no figure, not a zero.
- For a screen reader the drawing has one label that says each edge in words, "pay comes before shop".
- A graph with no edge is not drawn. The page says what is missing and gives the command that records it: `ww project edit <name> --add-upstream <other>`, or `ww config set skills.rules_file <path>`.

This clause covers PRD-FV.

## Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Are 7 days seven calendar days or 168 hours? | AI 查 | DSGN-DS; `Filters.where` in `src/ww/dashboard/queries_v2.py` counts 168 hours for the filter bar |
| Does a long session count today? | AI 查完人决定 | DSGN-DS; QUES-CT |
| Is this what the older dashboard showed? | 人决定 | UNKNOWN; the older dashboard is not on this machine (QUES-CS) |
| Where do the edges between skills come from? | AI 查 | DSGN-DT; `src/ww/analytics/hooks/skill_gate.py` `required` |
| Is a drawing library needed? | AI 查 | DSGN-DU; the graphs on record are small: the catalog on the owner's machine held 14 projects on 2026-12-25 (TST-FV) |

## Drawbacks and risks of this part

- Several arrows that pass columns in the same row share one line between the rows and cannot be told apart there. Their ends still show where each goes.
- The catalog on the owner's machine names no upstream or downstream project yet (TST-FV), so the Projects page shows the sentence and no drawing until the owner records one.
- The table asks the database with four periods at each load of the Overview. On the owner's database it took 0.35 seconds on 2026-12-25 (TST-FV).

## Reversibility of this part

The three routes and the three sections of the pages can be removed without touching stored data: nothing is written.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with DSGN-DS to DSGN-DU |
| 0.2 | 2026-12-25 | After review: circles, equal widths, sections that fail alone, a catalog that cannot be read; the figures differ from the filter bar's |
| 0.3 | 2026-12-26 | Moved from a part of the analytics-dashboard design (ARD-DO) |
| 0.4 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.5 | 2026-12-26 | The clauses name the new requirements PRD-FV |
| 0.6 | 2026-12-26 | "Only mine" in place of the switch |
| 0.6.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
