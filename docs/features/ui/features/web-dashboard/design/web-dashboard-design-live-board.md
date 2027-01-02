---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-14
---

# Web Dashboard — Design: the live board and spec progress

A part of the [web dashboard design](web-dashboard-design.md). This is a part of the [live sessions design](web-dashboard-design-live-sessions.md), which holds the required sections and the open questions. The requirements are in the [PRD](../prd/web-dashboard-prd-live-sessions.md).

Which clause is built, and since when, is in the [implementation plan](../impl-plan/web-dashboard-impl-plan-02-live-sessions.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

## Terms

| Term | Meaning |
|---|---|
| Hook | A script Claude Code runs when a named event happens in a session, such as the end of a turn |
| State record | One small file per session in `~/.ww/analytics/live/`, replaced by the hooks at every event. The dashboard writes to it once, to mark a session it finds closed |
| Running list | What `claude agents --json` prints: the sessions whose process is alive, with Claude Code's own state for each. It leaves out the teammates of an agent team that run in panes of their own; the server adds them from the process list (design of walter-worker-swarm, DSGN-K) |
| Board | The part of the Live page that shows the running sessions |
| Status line | The text Claude Code prints below its prompt, with model, cost, and context use |
| Subagent | A second agent that a session starts for a piece of work and that reports back to it |
| Token | The unit in which a model counts text, a short word or a part of one |
| Pane | One of the parts a tmux window can be divided into |
| Plugin | A package that adds skills and tools to Claude Code |
| Turn | One prompt from the user and everything Claude does before it stops |
| Checkout | One working folder of a git repository. A repository can have several, called worktrees, each on its own branch |
| Spec folder | The folder of one feature below `docs/features/` that holds its document folders, such as `prd/` and `design/` |
| Document type | One of `prd`, `design`, `impl-plan`, `test-plan`, `decision-history`, or in older features `spec`, one document in place of the first two; a research feature uses `proposal`, `synthesis`, `judgment-log`, `monitoring-plan`, `verification` instead |

## DSGN-CB — Where the live data comes from

Four sources are joined for each session. No source alone is enough, and the table says what each one adds.

| Source | What it gives | Why the others do not have it |
|---|---|---|
| State record | What happened last: the tool that runs, the user's last prompt, how the last reply ended, when the state began | The running list has only a one-word state |
| Running list | Whether the process is alive, the session's name, Claude Code's own state | No hook runs when a terminal is killed |
| tmux | The window and pane the process is in now | A session can be moved after its last event |
| Analytics database | Totals up to the end of the last turn, and the last prompt and reply when the state record lacks them | The state record counts only the turn that runs |

A session is on the board when the running list holds it, or when its record says it is open and the list cannot be asked. A call that walter-worker itself makes to `claude -p`, for a summary or lessons, is in the running list too and is no session: it runs in the folder `~/.ww/model-calls/`, and the board leaves out what runs there. A record with an event in the last five seconds is believed, because the list may not hold a new session yet. A session the list no longer holds is closed; it stays on the board, greyed, for ten minutes. A session whose last event is older than 48 hours is left out, whether it runs or not (ARD-CA). The page asks for the states every three seconds and redraws the clocks every second. The page is put on the screen only after its first answer; a first answer slower than a second does not stop the asking, which ends only when the page has been on the screen and is gone again. A browser may ask less often for a tab that is hidden. When the server marks a session as closed it first checks that no hook has written the record in the meantime, because that event is newer. This implements PRD-CB and PRD-CC, and answers QUES-O of the entry design.

This clause covers PRD-EL.

## DSGN-CC — The states

The state follows from the events. It is then corrected by the running list, and after that by how the last reply ended. The first row that applies decides.

| State | When |
|---|---|
| closed | The session has exited, or the running list no longer holds it |
| unknown | The running list cannot be asked, and a working or waiting record has been silent for 30 minutes |
| working | Claude Code says the session is busy with a turn, or the running list cannot be asked and the record says so |
| waiting | Claude Code says the session waits, with a choice or a permission open in its terminal, or the list cannot be asked and the record says so |
| ready | The turn has ended, and the reply says that the work is finished or asks for the last step (DSGN-CD) |
| waiting | The turn has ended, and the reply ends with any other question, or with a statement that the work goes on only after the user's word |
| working | The turn has ended, none of the above holds, and a program the session started still runs |
| idle | The turn has ended, and none of the above holds |

Claude Code itself calls a session idle in both of the cases where the reply ends with a question. The user must act in those cases, so the page does not follow it there. This replaces the state table of the entry design's DSGN-J and implements PRD-CD.

The running list calls a session busy in two cases: a turn runs, or the turn has ended and a program it started in the background still runs. Until 2026-12-14 both were shown as working, so a session that asked for a merge while such a program ran looked busy for over an hour. Claude Code tells the two apart in the file it keeps for each of its processes, `~/.claude/sessions/<process id>.json`, where the second case has the status `shell`. That file is not documented (seen with version 2.1.346). When it is missing, cannot be read, or names another session, what the list says stands. The row says "a program still runs in the background", and the time the program takes does not count as active time.

This clause covers PRD-ER.

## DSGN-CD — When a session is ready

The hook that runs at the end of a turn receives the last reply. It reads only how that reply ends, and it decides by words, not by looking at git.

| How the reply ends | Result |
|---|---|
| A question that asks to merge, deploy, or put something online | ready to merge |
| A question that asks to open a pull request | ready for a PR |
| A question that asks to commit or push | ready to commit |
| A question that asks to review, or a statement that it is the user's turn to review | ready for review |
| No question, and the reply holds 🎉, or its first line is marked 🟢 and says the work is done | ready |
| Several questions, one of which is not for a last step | not ready: waiting |
| Any other question | not ready: waiting |
| A statement that waits for the user's word, such as 「你确认后我就开始」, 「回复「可以」」, 「还等你决定」, "tell me which variant you want" | not ready: waiting |

A question counts when it ends the last paragraph, when it is followed by a list of answers, when it is marked ❓, or when it stands inside the last paragraph and is put to the user ("要我…吗？", "shall I…?"). Words that say what will not be done, such as "不提交", are ignored, and so is a merge of "these" or "two" things, the "release notes", and the "commit hook", which are questions about the code. Only the sentences that ask are read; the rest of the paragraph tells what was done. A word for something merged already, such as 「合并后的版本」 or 「已合并的分支」, describes a thing and is ignored.

A statement waits when it names an answer to give (「回复「…」」) or says that the user has to decide, confirm, or answer. One that only offers something, with 「如果」, 「的话」, 「随时」, or "if", does not wait, unless it names the answer to give. Before 2026-12-14 a statement never waited, and a session that had stopped for the user's word was shown as idle.

The rules were set against 110 real replies on 2026-12-13. The reading by sentence and the rules for statements were set against 1,220 on 2026-12-14, and 70 of those went from idle to waiting. The rules can be wrong, because a reply is free text; the cost of a mistake is that a session stands in the ready column instead of the waiting one, with its reply shown beside it (QUES-CB).

## DSGN-CE — The board

The board has two views, chosen with two buttons above it and remembered in the browser. "By project" has one group per project, in alphabetical order, and the cards of a group are ordered as [DSGN-CZ](web-dashboard-design-live-cards.md#dsgn-cz) says (ARD-CT). A project is a repository, not a folder: the checkouts of a repository stand side by side in `<repo>-worktrees`, as `ww feature start` makes them. A session in any of them, or in that folder itself, belongs to the project `<repo>`. The same name is used on every page and in the filter. Sessions recorded before 2026-12-14 under the name of such a folder are renamed when the database is opened (`project_from_cwd` in `analytics/normalize.py`, `_migrate_worktree_projects` in `analytics/db.py`).

"By state" has four columns: idle, working, waiting, ready. A column is ordered by DSGN-CZ too, and each row names its project. A session whose state is unknown stands in the idle column, and a closed one is in no column. On a narrow window the four columns become two, then one.

| Part of a row | Color |
|---|---|
| State label | grey, blue, yellow, or green (PRD-CD) |
| Session name | the page's text color, bold |
| tmux place | brown; tmux writes the target as `name:window.pane`. Each index is shown as tmux reports it when its configured base is nonzero. The default zero-based index is displayed from 1, so `lab:0.1` shows "lab" in the tmux row and "screen 2" in the tmux position row. The position omits the window number for the first window. The exact target shows on hover |
| Feature, files, and progress | DSGN-CQ; hidden while the card is folded (DSGN-DD, ARD-CV) |
| What Claude said last | light clay on a brown background ([ui DSGN-D](../../../design/ui-design.md#dsgn-d)) |
| What the user said last | white on a bluish background |
| Context, turn, tool calls, and the rest of the status line | [DSGN-DB](web-dashboard-design-live-cards.md#dsgn-db) |

A session that opens comes in with a movement, and one that closes fades. A change of state is marked by a short flash, and a count that rises is marked too. A card that changes place glides there (DSGN-DA). None of this plays for a user whose system asks for less motion. This implements PRD-CE and PRD-CF.

While the Live page is open, the title of the browser tab shows how many of its sessions wait for the user (PRD-EV).

This clause covers PRD-EL (by state), PRD-EM.

## DSGN-CF — What was said last

The row shows the last words of each side, and the side that spoke last stands below: the user while Claude works, Claude otherwise. A question is shown with its answers, numbered as the terminal numbers them when it comes from a choice dialog. The hook keeps the last 300 characters of a question in a reply, 600 of a choice dialog, and 200 of a prompt. Any other reply is cut to three lines and a prompt to two. The Markdown marks of a reply, such as `##` and `**`, are left out. An answer the user gives in a choice dialog counts as the user's last words.

Claude Code also sends messages of its own through the prompt event, for example when a background task ends. They start with a tag in angle brackets. Such a message starts a new stretch of work but does not replace the user's last words. The command a tool runs and the text given to a subagent are not shown on the board, because either can hold a secret. For the same reason, the part of a web address after the question mark is left out. The timeline of a session, the failures on Insights, and the lookups on Memory do show what a tool was given, as the database holds it.

A waiting card offers the answers to click, as [DSGN-DG](web-dashboard-design-live-answers.md#dsgn-dg) says (ARD-DB). This implements PRD-CG.

This clause covers PRD-ET.

## DSGN-CG — How full the context is

Claude Code writes each reply to the session's transcript together with the number of tokens its request held. The page takes the last such number and divides it by the size of the model's context window. On 2026-12-13 the result was equal to the percentage in the status line for the eight running sessions that had one; a ninth had no conversation yet.

The window is known for the models measured so far, the Opus 5 and Fable 5 families, at one million tokens. The status line gives the window of every model, and its figure takes precedence (DSGN-CX). For any other model without that figure, the row gives the number of tokens without a percentage (QUES-CD). After a compaction, which is when Claude Code shortens a full conversation, the new size is not known until the next reply. The row then says "just compacted" and shows the size before it on hover. Only the end of the transcript is read, and more of it when neither a reply nor a compaction is there: one session had written 600 KB after its compaction, and its row showed nothing.

The number does not say how near a compaction is. In the owner's transcripts compaction happened at about 370,000 tokens, which the row shows as 37%. The row keeps this figure, as the status line does (QUES-CC). This implements PRD-CI.

This clause covers PRD-EU.

## DSGN-CH — The feature a session works on

A session names its feature by what it edits. The first rule that gives an answer is used.

1. **The spec it edited last.** When a session writes a file in a document folder of a spec, the hook puts that spec folder in the state record. The database's list of edited files gives the same for earlier turns. When the worktree has been renamed or removed since, the same spec folder is looked for in the session's own checkout, then in the main checkout beside the old worktree, then in the other worktrees there.
2. **Its last change.** The feature gate logs each edit and each commit it lets through, with the feature of the checkout, in `~/.ww/analytics/sessions/<id>/edits.jsonl`. The last line names the feature and the checkout. A commit made in a shell counts here, although rule 1 does not see it.
3. **The marker of its folder.** `ww feature activate` writes the name of the active feature into the folder's `CLAUDE.local.md`. The name leads to a spec folder of the same name in that checkout. When there is no such folder the row gives the name and says "no spec".
4. **None.** The row says "no feature".

For rule 1, only an edit made with Claude Code's own editing tools is seen. A document changed by a shell command is not, because a command that names a document may only read it.

The folder comes last because it follows every `cd`: on 2026-12-14 a session that had worked on one feature all day was shown with another, because it had looked into the main checkout.

The edited file comes first because the folder a session was started in often says nothing. On 2026-12-13 nine sessions ran, and several of them had been started in a folder that holds several checkouts and has no marker. One had been started in a checkout marked for one feature and was editing the spec of another. The order is the answer to QUES-CA. This implements PRD-CJ.

This clause covers PRD-ES.

<a id="dsgn-ci--how-long-the-rule-files-are"></a>

## DSGN-CI — How long the rule file is

The row gives the number of lines of `CLAUDE.local.md` in the checkout the session works in: the checkout of its spec folder, else the top of the repository its folder is in, else the folder itself. When there is none, the tile says "none". `CLAUDE.md`, the user's own `~/.claude/CLAUDE.md`, and the files in the folders above, which Claude Code loads too, are not counted: the owner looks after `CLAUDE.local.md` only (ARD-CQ). This implements PRD-CK.

## DSGN-CJ — How progress is counted

The server reads the documents of the spec folder each time it is asked and something in the folder has changed. Parts of a document count with its entry file. Files under `raw/`, `how-to` documents, and examples in code blocks do not count. The counts rest on marks in the documents, never on a guess about their meaning.

| Count | Where | What is counted |
|---|---|---|
| Lines | every document type | The lines of the type's files, added up |
| Decisions | `decision-history` | Rows of the Decision Log with an `ARD-` identifier, without struck rows. In a research feature, `KJ-` rows of the judgment log |
| Questions | any document's Open Questions table | Rows with a `QUES-` identifier |
| Confirmed (answered) | the same rows | Rows that are struck, or whose answer starts with a word that closes it: Decided, Answered, Closed, Resolved, 已定, 已决定, 已回答, 已解决, 已答, 已关闭, 不再适用. A date may stand before it |
| Blocking | the same rows | Unanswered rows whose last column starts with yes or 是 |
| Tasks | `impl-plan` | Sections whose heading starts with an `IMPL-` identifier, without struck ones and without those marked dropped |
| Tasks done | the same sections | Sections with the mark of DSGN-CL that says done |
| Tests | `test-plan` | Rows or headings with a `TST-` identifier, without those whose result says not applicable |
| Passed and failed | the same rows | Rows whose Result says pass or fail (DSGN-CL) |

A task or a test without a mark is counted as having none, and the row says so: "12 without a mark" is not the same as "0 of 12 done". The row then gives no score and its bar is striped, and a feature without a decision history gives no number of decisions. This follows PRD-E of the entry PRD: what is not recorded is shown as missing, not as zero.

The stage is the first row of this table that applies.

| Stage | When |
|---|---|
| requirements | there is neither a design nor a `spec` |
| design | there is no implementation plan |
| design | no task is marked done or in progress, and a blocking question is open |
| planned | no task is marked done or in progress |
| building | some tasks are not done |
| testing | every task is done, and some test has not passed |
| done | every task is done and every test has passed |

A research feature has no such tasks or tests; its stage is "research". This implements PRD-CL, PRD-CM, and PRD-CN.

This clause covers PRD-EO.

## DSGN-CK — The link to the spec pages

The name of the feature links to its pages in the session's own checkout, so that the pages belong to the branch the session works on. The server offers them at `/checkouts/<name>/`, where the name is that of the checkout's folder. When two checkouts share a folder name, the one the board met second has its parent folder's name in front, so after a restart such an address can lead to the other one. It offers only checkouts that the board has named, and from each only the folder of built pages, `docs/book/html`. The tiles of the files do not link to these pages but to the files themselves (DSGN-CR). The pages at `/specs/` stay as they are: they show each project's main checkout.

A spec page can come from any branch, including one that somebody else wrote, and it may run scripts. The server therefore sends every file under `/checkouts/` and `/specs/` with the header `Content-Security-Policy: sandbox`, with scripts allowed. This includes pictures, because an SVG can hold a script. The browser then gives the page an origin of its own: its diagrams and buttons work, but a script in it can neither read the dashboard's data nor send a write.

When a document was changed after its page was built, the row says "pages out of date". In a checkout with no built pages the name links to the first document's file. This implements PRD-CO and the last part of PRD-CP.

This clause covers PRD-FU.

## DSGN-CL — What the SDD skills write

The counts of DSGN-CJ need two marks. The spec standard has had them since 2026-12-14 (QUES-CE). Both are plain text that a person can read and write.

| Mark | Where | Form |
|---|---|---|
| Status of a task | a line of its own in each `IMPL-` section | `Status: todo`, `Status: in progress`, or `Status: done 2026-12-13 (PR #81)` |
| Result of a test | a column named Result in the Test Cases table, or a line `Result:` when each test is a section of its own | `pass 2026-12-13`, `fail 2026-12-13: reason`, or `not run` |

The Chinese forms `状态：` with 未开始, 进行中, 已完成 and 结果 with 通过, 失败, 未跑 mean the same. The line `现状：已完成`, which existing plans use, counts as done.

| Skill | What it has to do |
|---|---|
| spec-write | Write a status line for each new task and a Result column for each new test table |
| implement | Set a task to in progress when it starts, and to done with the date and the commit or pull request when its tests pass |
| auto-tdd, implement | Write each test's result after it has run |
| spec-publish | Rebuild the pages of the checkout it is run in, so that the row's link shows the current documents |

No skill calls the dashboard. A skill writes the documents and the pages, and the dashboard reads them at its next request, so there is no second copy of the progress that could disagree. The skills live in the repository `the-super-lab`, whose document standard names the two marks (QUES-CE). A task given up (`dropped`, `不做`) and a test that does not apply (`n/a`, `不适用`) are left out of the counts. This implements PRD-CP.

## DSGN-CM — The interface

`GET /api/v2/sessions/live` answers with the server's time and a list of sessions. Besides the totals, each session has these fields.

| Field | Content |
|---|---|
| `id`, `last`, `prompts`, `tool_count`, `active_min` | The session, the time of its last event, its turns, its tool calls, and the minutes it was worked in |
| `state`, `since`, `ready_for` | The state (`working`, `waiting`, `ready`, `idle`, `ended`, or `unknown`), when it began, and for a ready session what it is ready for: merge, pr, commit, review, or done |
| `question`, `reply`, `prompt` | The open question with its answers, how the last reply ended, and the user's last words |
| `tool`, `detail`, `waiting_for` | What the session does or waits for now |
| `asks` | The models the session asked with `ww ask` in the last 48 hours: tool, model, role, state and times, in the order of the card ([walter-worker-swarm DSGN-AG](../../../../walter-worker-swarm/design/walter-worker-swarm-design-call-record.md#dsgn-ag--the-lines-on-the-card)) |
| `tmux`, `name`, `project` | Where the session is and what it is called |
| `tmux_position` | The displayed window number, screen number and whether this is the first window, or null when the live tmux position is unavailable or the tmux session has only one pane |
| `context` | The tokens in the context and the percentage; after a compaction only `compacted`, the tokens before it; or nothing |
| `status` | What the status line showed last: the model, its effort, the cost, the lines added and removed, and when (DSGN-CX); or nothing |
| `rules` | The number of lines of `CLAUDE.local.md`, and the folder and the address it is in |
| `spec` | The feature's name, its stage, its counts, its documents with their lines and addresses, the address of its pages, and whether they are out of date; only the name and no stage when the feature has no spec; or nothing |

Times are in seconds since 1970. The request reads the documents and needs the dashboard's login when a password is set. Without a password, every program on this machine can read the last words of every session; a website cannot (DSGN-A). There is no request that acts on a session.

## DSGN-CQ — Files as tiles, progress as bars

A row shows the files of a session as tiles, in the way a game shows its items: each kind has a color and a sign of its own, so that it is found by its looks and not by reading. From top to bottom, the row has the rule file, the spec documents, the counts of decisions and questions, the bar of the tasks, and the bar of the tests. A tile gives the number of lines and opens the file itself (DSGN-CR).

| Kind of file | Color | Sign |
|---|---|---|
| `CLAUDE.local.md` | yellow | shield with a mark in it |
| PRD, proposal | blue | target |
| design, synthesis | lilac | pen |
| implementation plan, monitoring plan | mint | checklist |
| test plan, verification | green | flask |
| decision log, judgment log | orange | signpost |

The state of a file is shown by the edge of its tile and not by its color. A full edge means that the file exists. A dashed, colorless tile with "none" means that it does not, so a missing document is seen as an empty place. A yellow dot means that the document was changed after its page was built. The five places of a software spec are always drawn; a research feature shows only the documents it has, and a `spec` document has a tile of its own with the look of the design.

Each bar has one stretch for each state, as long as its share: green for done or passed, blue for in progress, red for failed, dark for to do or not run, and striped for tasks and tests without a mark. The words above the bar have the same colors. The stage of the feature has a color too. Lilac and mint are not in Benjamin Blue; they were added because the theme's other colors do not tell this many kinds apart. This implements PRD-CU.

This clause covers PRD-EP.

## DSGN-CR — The tiles open the files on the disk

A tile opens the Markdown file itself in a side panel over the right half of the window, as it is on the disk at that moment (ARD-DA). This applies to `CLAUDE.local.md` and each document of the spec. Most changes are made in Markdown, and the HTML pages are built later or not yet at all.

The panel drifts in from the right edge, has a half-transparent background, takes the height of the window and half its width (nearly all of a narrow one), and scrolls the file inside it. Escape, the panel's close button, or a click beside the panel closes it, and the focus goes back to the tile. A click with a key held, or a middle click, still opens the file in a window of its own; there the page has the bar of DSGN-CA, and in the panel it has none.

A browser does not open a `file://` address from a page that came over `http://`. The server therefore reads the file and shows it formatted at `/local/<name>/<path>`, where the name is that of the checkout as in DSGN-CK. The full path on this machine stands at the top of the page, can be selected with one click, and is also the tooltip of the tile. When a document has several parts, the page lists the other files of its folder.

The server shows only the two rule files at the top of a checkout the board has named, and the Markdown files below its `docs` folder. A path or a link that leads out of the checkout, or to a file of another kind, is not found. HTML inside a file is shown as text, and the page may load and run nothing. The address needs the same login as the rest of the dashboard. This implements PRD-CV.

This clause covers PRD-EQ.

<a id="dsgn-cx"></a>

## DSGN-CX — What the status line shows

Claude Code runs the owner's status line script again and again while a session works, and hands it a JSON document with the figures of the session. The script shows them in the terminal. It also passes the document on to `~/.coworker/analytics/hooks/status_line.py`, which the installer puts there, and adds the two figures it works out itself.

```
printf '%s' "$input" | ~/.coworker/analytics/hooks/status_line.py "cost=$cost_usd" "window=$actual_ctx_window" >/dev/null 2>&1 &
```

The script is the owner's and not part of walter-worker, so the installer does not change it. The line runs in the background and prints nothing, because what the script prints is the status line. Without the line the dashboard works as before and shows none of the figures of this clause.

| Figure | Where it comes from | Where it is shown |
|---|---|---|
| Model and effort | The JSON document | The Live page, in the status block of DSGN-DB |
| Cost | The script, which prices models other than Claude's with their own rates; else the JSON document | The Live page; the Session history and the Overview |
| Context window | The script; else the JSON document | The share of DSGN-CG is worked out with it, for every model |
| Lines added and removed | The JSON document | The Live page |

One file per session, `~/.ww/analytics/status/<session>.json`, holds the last figures and their time. Each drawing of the status line replaces it, and it stays after the session has ended. The page reads it every three seconds with the rest of the row. A figure that was not given is left out of the row and is never shown as zero.

Claude Code counts the cost and the lines for one run of its process. When a session is resumed, the counter can start again from zero or go on. That is inferred from its own notes in `~/.claude.json`, which hold the cost of one session per project; no resume was observed. The file therefore keeps the figures of this run apart from the sum of the runs before it, and shows both added up.

| What comes in | What happens |
|---|---|
| A new run, and a counter is lower than before | The last figures of the run before are added to the sum |
| A new run, and no counter is lower | The counter went on; nothing is added |
| The same run, and a figure is lower | The figure before stays: this drawing is older and finished late, or a new run has not been recorded yet |
| A cost the script worked out itself | It covers the whole transcript, so it stands alone |

The file also keeps the first cost shown for the session as `first`: a session that goes on from another under a new id starts with the cost of that one ([DSGN-CO](web-dashboard-design-usage-pages.md)).

A run is recognized by the process that the `SessionStart` hook records. If a run that begins anew passed the last figure of the run before in its first drawing, it would be taken for one that went on. The first figure of such a run is near zero, so this is not expected.

The tokens in the context still come from the transcript, which also shows a compaction. The status line's figure is used only where the transcript has none yet.

Where the database has another cost, the status line's is shown, because the database is brought up to date only after a reply (ARD-CN). The import puts the status line's cost into the database, so the totals and the sort by cost have it too. Sessions from before this was installed have no cost; a transcript carries no price, and nothing is estimated. The branch, the last commit, and the changes not yet committed are in the status line too and are not stored: they belong to the folder and not to the session. The Live page reads the branch from the folder itself (DSGN-DB). This implements PRD-H.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with DSGN-CA to DSGN-CO |
| 0.2 | 2026-12-13 | Review fixes in DSGN-CB to DSGN-CF, DSGN-CI to DSGN-CK, DSGN-CM to DSGN-CO; DSGN-CP added (ARD-CH, ARD-CI) |
| 0.3 | 2026-12-14 | DSGN-CQ added; the tmux place is said in words (ARD-CJ) |
| 0.4 | 2026-12-14 | DSGN-CR added; DSGN-CK and DSGN-CQ follow it (ARD-CK) |
| 0.5 | 2026-12-14 | DSGN-CN: the left column is a tree (ARD-CL) |
| 0.6 | 2026-12-14 | Read against the code: DSGN-CB, CG, CK, and CM follow it; a compaction is named, and every spec file is kept apart |
| 0.7 | 2026-12-14 | DSGN-CC and DSGN-CD: a statement can wait for the user, and only the sentences that ask are read |
| 0.8 | 2026-12-14 | DSGN-CH: the last change names the feature before the folder does; `spec` documents; replies without Markdown marks |
| 0.9 | 2026-12-14 | DSGN-CE: the checkouts of a repository are one project |
| 0.10 | 2026-12-14 | DSGN-CS added: sessions of scripts and trials stand apart (QUES-CI) |
| 0.11 | 2026-12-14 | DSGN-CS: every figure under the filters leaves out what a script ran |
| 0.12 | 2026-12-14 | DSGN-CT added: the verdicts of the Memory page |
| 0.13 | 2026-12-14 | DSGN-CO: skills never used, average time without missing values, folders on the Files page |
| 0.14 | 2026-12-14 | DSGN-CU added: what the Evolution page counts |
| 0.15 | 2026-12-14 | DSGN-CV added: the knowledge graph |
| 0.16 | 2026-12-14 | DSGN-CV: a point names its sessions |
| 0.17 | 2026-12-14 | DSGN-CV: the date of the code |
| 0.18 | 2026-12-14 | DSGN-CW added: whether asking memory helps; the time of a prompt |
| 0.19 | 2026-12-14 | DSGN-CW: the tokens of a turn |
| 0.20 | 2026-12-14 | DSGN-CW: why a question got no answer |
| 0.21 | 2026-12-14 | DSGN-CT: which summaries are counted |
| 0.22 | 2026-12-14 | DSGN-CT: one total of sessions on the page |
| 0.23 | 2026-12-14 | DSGN-CO: the median time of a tool |
| 0.24 | 2026-12-14 | DSGN-CW: the model of a turn |
| 0.25 | 2026-12-14 | DSGN-CO, DSGN-CW: what a subagent did counts |
| 0.26 | 2026-12-14 | DSGN-CX and DSGN-CY added; DSGN-CG, CI, CM, CQ, and CR follow the owner's answers (ARD-CN, ARD-CP, ARD-CQ) |
| 0.27 | 2026-12-14 | DSGN-CX: a resumed session keeps the cost of its earlier runs |
| 0.28 | 2026-12-14 | DSGN-CP: no test touches the developer's live records |
| 0.29 | 2026-12-15 | DSGN-CE, CG, and CX point to the live cards part, which holds the order and the status block (ARD-CT, ARD-CU) |
| 0.30 | 2026-12-15 | DSGN-CA: the bar on top of spec and file pages, and the list of every project (ARD-CY) |
| 0.31 | 2026-12-15 | DSGN-CR: a tile opens its file in a side panel (ARD-DA) |
| 0.32 | 2026-12-16 | A waiting card can be answered (ARD-DB) |
| 0.33 | 2026-12-16 | DSGN-CO: the wave of a skill's last 3 months (ARD-DG) |
| 0.34 | 2026-12-16 | Flags joins the Analysis group (SDD ARD-DF) |
| 0.35 | 2026-12-25 | DSGN-CU: what an approved draft says |
| 0.36 | 2026-12-25 | DSGN-CL: the spec standard has the two marks |
| 0.37 | 2026-12-25 | DSGN-CC: a program in the background does not hide that a session waits |
| 0.38 | 2026-12-25 | DSGN-CG: the size is found however much was written after it |
| 0.39 | 2026-12-25 | DSGN-CA: where the links of `/specs/` are kept, also from an installed package (walter-worker PR #144) |
| 0.40 | 2026-12-25 | DSGN-CU, DSGN-CV, DSGN-CW: links to deleted documents replaced by what they said |
| 0.41 | 2026-12-26 | Moved from the part on live sessions of the analytics-dashboard design (ARD-DO); DSGN-CA, DSGN-CN, DSGN-CP and DSGN-CS went to its entry, DSGN-CO and DSGN-CT to DSGN-CW to usage-graphs, and DSGN-CY to session-history |
| 0.42 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.43 | 2026-12-26 | Terms: the running list leaves out teammates in panes, and the server adds them (0da6bd21, 9e246e2e, walter-worker-swarm) |
| 0.44 | 2026-12-26 | The clauses name the new requirements PRD-EL to PRD-FU |
| 0.45 | 2026-12-26 | DSGN-CX: the first cost shown is kept (PRD-FG) |
| 0.45.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.46.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.47.0 | 2026-12-27 | DSGN-CB: walter-worker's own model calls are not on the board |
| 0.47.1 | 2026-12-28 | DSGN-CE: the colors of what was said last (ui ARD-E) |
| 0.48.0 | 2026-12-28 | DSGN-CM: the field `asks` (cicidi/walter-worker#277) |
| 0.48.1 | 2027-01-02 | DSGN-CE and DSGN-CM: tmux location respects configured indices (cicidi/walter-worker#332) |
| 0.48.2 | 2027-01-02 | DSGN-CE: separate rows for the tmux session and position (cicidi/walter-worker#332) |
