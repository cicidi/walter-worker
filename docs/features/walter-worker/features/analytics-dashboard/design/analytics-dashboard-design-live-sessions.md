---
feature: analytics-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-14
---

# Analytics Dashboard — Design: live sessions and spec progress

This is a part of the [analytics dashboard design](analytics-dashboard-design.md), which holds the required sections and the one list of open questions. The requirements are PRD-CA to PRD-CW in the [PRD part](../prd/analytics-dashboard-prd-live-sessions.md).

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as DSGN-J, refers to the entry file.

Which clause is built, and since when, is in the [implementation plan part](../impl-plan/analytics-dashboard-impl-plan-03-live-sessions.md). Terms used across walter-worker are in the [glossary](../../../design/walter-worker-design.md#glossary).

## Terms

| Term | Meaning |
|---|---|
| Hook | A script Claude Code runs when a named event happens in a session, such as the end of a turn |
| State record | One small file per session in `~/.coworker/analytics/live/`, replaced by the hooks at every event. The dashboard writes to it once, to mark a session it finds closed |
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

## DSGN-CA — One site

The server offers three places: the home page at `/`, the dashboard at `/dashboard/`, and the specs at `/specs/`. The home page has one entry for the specs and one for the dashboard; the specs entry is inactive while no project has spec pages. The dashboard's left column has "← Home" at its top. A project's spec pages are files its own builder wrote, which know nothing of the site, so the server adds a thin bar at the top of each page as it sends it: Home, All specs, the project, and Dashboard (ARD-CY). The file pages of DSGN-CR get the same bar. "All specs" is `/specs/`, a list of every project with spec pages, made anew each time it opens. The links to the projects' pages are kept in `web/` of the checkout, or in `~/.coworker/web` when the server runs from an installed package; the setting `dashboard.web_dir` names another folder (`tests/python/test_web_site.py` `test_the_website_folder_of_an_installed_package`). An address from before the home page, such as `/#/sessions`, leads on to the dashboard. This implements PRD-CA.

## DSGN-CB — Where the live data comes from

Four sources are joined for each session. No source alone is enough, and the table says what each one adds.

| Source | What it gives | Why the others do not have it |
|---|---|---|
| State record | What happened last: the tool that runs, the user's last prompt, how the last reply ended, when the state began | The running list has only a one-word state |
| Running list | Whether the process is alive, the session's name, Claude Code's own state | No hook runs when a terminal is killed |
| tmux | The window and pane the process is in now | A session can be moved after its last event |
| Analytics database | Totals up to the end of the last turn, and the last prompt and reply when the state record lacks them | The state record counts only the turn that runs |

A session is on the board when the running list holds it, or when its record says it is open and the list cannot be asked. A record with an event in the last five seconds is believed, because the list may not hold a new session yet. A session the list no longer holds is closed; it stays on the board, greyed, for ten minutes. A session whose last event is older than 48 hours is left out, whether it runs or not (ARD-CA). The page asks for the states every three seconds and redraws the clocks every second. A browser may ask less often for a tab that is hidden. When the server marks a session as closed it first checks that no hook has written the record in the meantime, because that event is newer. This implements PRD-CB and PRD-CC, and answers QUES-O of the entry design.

## DSGN-CC — The states

The state follows from the events, then is corrected by the running list, then by how the last reply ended. The first row that applies decides.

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

The running list calls a session busy in two cases: a turn runs, or the turn has ended and a program it started in the background still runs. Until 2026-12-14 both stood as working, so a session that asked for a merge while such a program ran looked busy for over an hour. Claude Code tells the two apart in the file it keeps of each of its processes, `~/.claude/sessions/<process id>.json`, where the second case has the status `shell`. That file is not documented (seen with version 2.1.346). When it is missing, cannot be read, or names another session, the list's word stands. The row says "a program still runs in the background", and the time the program takes does not count as active time.

## DSGN-CD — When a session is ready

The hook that runs at the end of a turn receives the last reply. It reads only how that reply ends, and it decides by words, not by looking at git.

| How the reply ends | Result |
|---|---|
| A question that asks to merge, deploy, or put something online | ready to merge |
| A question that asks to open a pull request | ready for a PR |
| A question that asks to commit or push | ready to commit |
| A question that asks to review, or a statement that it is the user's turn to review | ready for review |
| No question, and the reply holds 🎉, or its first line is marked 🟢 and says the work is done | ready |
| Several questions, of which one is not for a last step | not ready: waiting |
| Any other question | not ready: waiting |
| A statement that waits for the user's word, such as 「你确认后我就开始」, 「回复「可以」」, 「还等你决定」, "tell me which variant you want" | not ready: waiting |

A question counts when it ends the last paragraph, when it is followed by a list of answers, when it is marked ❓, or when it stands inside the last paragraph and is put to the user ("要我…吗？", "shall I…?"). Words that say what will not be done, such as "不提交", are ignored, and so is a merge of "these" or "two" things, the "release notes", and the "commit hook", which are questions about the code. Only the sentences that ask are read; the rest of the paragraph tells what was done. A word for something merged already, such as 「合并后的版本」 or 「已合并的分支」, describes a thing and is ignored.

A statement waits when it names an answer to give (「回复「…」」) or says that the user has to decide, confirm, or answer. One that only offers something, with 「如果」, 「的话」, 「随时」, or "if", does not, unless it names the answer to give. Before 2026-12-14 a statement never waited, and a session that had stopped for the user's word stood as idle.

The rules were set against 110 real replies on 2026-12-13, and the reading by sentence and the statements against 1,220 on 2026-12-14: 70 of them went from idle to waiting. They can be wrong, because a reply is free text; the cost of a mistake is that a session stands in the ready column instead of the waiting one, with its reply shown beside it (QUES-CB).

## DSGN-CE — The board

The board has two views, chosen with two buttons above it and remembered in the browser. "By project" has one group per project, in the order of the alphabet, and the cards of a group are ordered as [DSGN-CZ](analytics-dashboard-design-live-cards.md#dsgn-cz--the-order-of-the-cards) says (ARD-CT). A project is a repository, not a folder: the checkouts of a repository stand side by side in `<repo>-worktrees`, as `coworker feature start` makes them, and a session in any of them, or in that folder itself, belongs to the project `<repo>`. The same name is used on every page and in the filter. Sessions recorded before 2026-12-14 under the name of such a folder are renamed when the database is opened (`project_from_cwd` in `analytics/normalize.py`, `_migrate_worktree_projects` in `analytics/db.py`).

"By state" has four columns: idle, working, waiting, ready. A column is ordered by DSGN-CZ too, and each row names its project. A session whose state is unknown stands in the idle column, and a closed one is in no column. On a narrow window the four columns become two, then one.

| Part of a row | Color |
|---|---|
| State label | grey, blue, yellow, or green (PRD-CD) |
| Session name | the page's text color, bold |
| tmux place | brown; tmux writes it as `name:window.pane` and counts from 0, so `lab:0.1` is the second pane of the first window. The row counts from 1 and says "lab · screen 2"; it names the window only when it is not the first. The exact place shows on hover |
| Feature, files, and progress | DSGN-CQ; hidden while the card is folded (DSGN-DD, ARD-CV) |
| What Claude said last | clay |
| What the user said last | white |
| Context, turn, tool calls, and the rest of the status line | [DSGN-DB](analytics-dashboard-design-live-cards.md#dsgn-db--the-status-block) |

A session that opens comes in with a movement, a change of state is marked by a short flash, a count that rises is marked, a session that closes fades, and a card that changes place glides there (DSGN-DA). None of this plays for a user whose system asks for less motion. This implements PRD-CE and PRD-CF.

## DSGN-CF — What was said last

The row shows the last words of each side, and the side that spoke last stands below: the user while Claude works, Claude otherwise. A question is shown with its answers, numbered as the terminal numbers them when it comes from a choice dialog. The hook keeps the last 300 characters of a question in a reply, 600 of a choice dialog, and 200 of a prompt. Another reply is cut to three lines and a prompt to two. The Markdown marks of a reply, such as `##` and `**`, are left out. An answer the user gives in a choice dialog counts as the user's last words.

Claude Code also sends messages of its own through the prompt event, for example when a background task ends. They start with a tag in angle brackets. Such a message starts a new stretch of work but does not replace the user's last words. The command a tool runs and the text given to a subagent are not shown on the board, because either can hold a secret; of a web address the part after the question mark is left out for the same reason. The timeline of a session, the failures on Insights, and the lookups on Memory do show what a tool was given, as the database holds it.

A waiting card offers the answers to click, as [DSGN-DG](analytics-dashboard-design-live-answers.md#dsgn-dg--what-the-card-shows) says (ARD-DB). This implements PRD-CG.

## DSGN-CG — How full the context is

Claude Code writes each reply to the session's transcript together with the number of tokens its request held. The page takes the last such number and divides it by the size of the model's context window. On 2026-12-13 the result was equal to the percentage in the status line for the eight running sessions that had one; a ninth had no conversation yet.

The window is known for the models measured so far, the Opus 5 and Fable 5 families, at one million tokens. The status line gives the window of every model, and its figure comes first (DSGN-CX). For another model without it the row gives the number of tokens without a percentage (QUES-CD). After a compaction, which is when Claude Code shortens a full conversation, the new size is not known until the next reply. The row then says "just compacted" and shows the size before it on hover. Only the end of the transcript is read, and more of it when neither a reply nor a compaction is there: one session had written 600 KB after its compaction, and its row showed nothing.

The number does not say how near a compaction is. In the owner's transcripts compaction happened at about 370,000 tokens, which the row shows as 37%; it stays so, as in the status line (QUES-CC). This implements PRD-CI.

## DSGN-CH — The feature a session works on

A session names its feature by what it edits. The first rule that gives an answer is used.

1. **The spec it edited last.** When a session writes a file in a document folder of a spec, the hook puts that spec folder in the state record. The database's list of edited files gives the same for earlier turns. When the worktree has been renamed or removed since, the same spec folder is looked for in the session's own checkout, then in the main checkout beside the old worktree, then in the other worktrees there.
2. **Its last change.** The feature gate logs each edit and each commit it lets through, with the feature of the checkout, in `~/.coworker/analytics/sessions/<id>/edits.jsonl`. The last line names the feature and the checkout. A commit made in a shell counts, which rule 1 does not see.
3. **The marker of its folder.** `coworker feature activate` writes the name of the active feature into the folder's `CLAUDE.local.md`. The name leads to a spec folder of the same name in that checkout. When there is no such folder the row gives the name and says "no spec".
4. **None.** The row says "no feature".

For rule 1, only an edit made with Claude Code's own editing tools is seen. A document changed by a shell command is not, because a command that names a document may only read it.

The folder comes last because it follows every `cd`: on 2026-12-14 a session that had worked on one feature all day was shown with another, because it had looked into the main checkout.

The edited file comes first because the folder a session was started in often says nothing. On 2026-12-13 nine sessions ran, and several of them had been started in a folder that holds several checkouts and has no marker. One had been started in a checkout marked for one feature and was editing the spec of another. The order is the answer of QUES-CA. This implements PRD-CJ.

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

## DSGN-CK — The link to the spec pages

The name of the feature links to its pages in the session's own checkout, so that the pages belong to the branch the session works on. The server offers them at `/checkouts/<name>/`, where the name is that of the checkout's folder. When two checkouts share a folder name, the one the board met second has its parent folder's name in front, so after a restart such an address can lead to the other one. It offers only checkouts that the board has named, and from each only the folder of built pages, `docs/book/html`. The tiles of the files do not link to these pages but to the files themselves (DSGN-CR). The pages at `/specs/` stay as they are: they show each project's main checkout.

A spec page can come from any branch, also one that somebody else wrote, and it may run scripts. The server therefore sends every file under `/checkouts/` and `/specs/`, pictures included because an SVG can hold a script, with the header `Content-Security-Policy: sandbox` with scripts allowed. The browser then gives the page an origin of its own: its diagrams and buttons work, but a script in it can neither read the dashboard's data nor send a write.

When a document was changed after its page was built, the row says "pages out of date". In a checkout with no built pages the name links to the first document's file. This implements PRD-CO and the last part of PRD-CP.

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
| `tmux`, `name`, `project` | Where the session is and what it is called |
| `context` | The tokens in the context and the percentage; after a compaction only `compacted`, the tokens before it; or nothing |
| `status` | What the status line showed last: the model, its effort, the cost, the lines added and removed, and when (DSGN-CX); or nothing |
| `rules` | The number of lines of `CLAUDE.local.md`, and the folder and the address it is in |
| `spec` | The feature's name, its stage, its counts, its documents with their lines and addresses, the address of its pages, and whether they are out of date; only the name and no stage when the feature has no spec; or nothing |

Times are in seconds since 1970. The request reads the documents and needs the dashboard's login when a password is set. Without a password, every program on this machine can read the last words of every session; a website cannot (DSGN-A). There is no request that acts on a session.

## DSGN-CN — The look and the left column

The colors are Benjamin Blue, the owner's own theme: a deep ocean blue ground, clay orange as the accent, and yellow, green, and red for what waits, what worked, and what failed. The layout follows CodeBurn, a desktop app that reports what AI coding costs: the left column is divided into named groups, and each part of a page stands in a panel with rounded corners. All text is set in one sans-serif family, and figures in a fixed-width one. The spec pages keep the look their builder gives them.

| Group | Pages |
|---|---|
| (none) | Overview |
| Session | Live, Session history |
| Analysis | Memory, Tools and skills, Files, Projects, Rules, Flags, Data health |
| Insight | Insights, Evolution |
| at the bottom | Spec |

The column is drawn as a tree, as in a file manager, so that the two levels are told apart at a glance. The first level, which is Overview, the groups, and Spec, is set large and bold with a sign in front: a folder for a group and a sheet for a page. A group also has a band behind its name. The pages of a group are set smaller, one step to the right, and hang on a line that comes down from the folder and ends at the last page. The open page has a lighter ground and an orange edge. A group cannot be folded, because all eleven pages fit into the window. In a narrow window the column becomes one row, without the lines.

Live has the address `#/live`. Session history keeps `#/sessions`, so that links kept from before go on working. Spec leads to the list of specs and is missing while no project has spec pages. Every text on the board has a contrast of at least 4.5 to 1 with its ground. This implements PRD-CQ and PRD-CR.

## DSGN-CO — The Tools and skills page

The page has three parts, in this order: skills, MCP servers, and the built-in tools. MCP servers are programs that give the agent further tools.

A skill is used in two ways. The agent loads it through the Skill tool, which the database holds as a tool call. Or the user types its name as a command, such as `/spec-write`, which the database holds as a message and not as a call. The page adds the two and shows each on its own. A typed command counts as a skill when it is installed in `~/.claude/skills`, was loaded through the tool at some time, or belongs to a plugin. Commands of Claude Code itself, such as `/clear`, are left out.

After Last used, a small wave shows each skill's uses in each 7 days of the last 13 weeks, the latest at the right, and sorts by the last 4 (PRD-DM, ARD-DG).

Under the table the page names the installed skills that no session on record ever used, whatever the filters say. They are the ones to remove, or to remember. On 2026-12-14 there were 18 of them.

A call whose time is 0 ms has no recorded time (the importer writes 0 for a missing one), so the median time leaves it out. Tools that Cursor calls `MCP:search_code` stand under MCP, as "server not recorded".

A resumed session holds a copy of the session it goes on from. A use of a skill that stands in two sessions counts once. The MCP and built-in tables count such copies: on 2026-12-13 they were 287 of 54,048 calls, half a percent. What a subagent loads or calls counts in the session that started it (QUES-CG), and the timeline of a session marks it. A retry is counted within one agent, since several can work at the same time. On 2026-12-13 the counts were compared with the transcripts by the identifier of each call: every load in a main transcript was in the database, except one made while the comparison ran. This implements PRD-CS.

**The Files page** folds the files into project, folder, and file. An agent can also read a folder, and that folder then has a row of its own in the database. It still opens as a folder: until 2026-12-14 such a row closed everything below it, and the three projects with the most activity could not be opened.

## DSGN-CP — How the pages are tested

Until 2026-12-13 no test opened a page. The server's answers were tested and the pages were looked at by hand, so a change could break what a page shows without any test failing. Three kinds of tests now share the work.

| Kind | What it proves | When it runs |
|---|---|---|
| Server tests | The numbers are right for known records | With every change, in CI |
| Browser tests, `tests/browser/` | The page shows those numbers, and each control does what it says | With every change, in CI in a job of its own, where a missing browser is a failure |
| The same pages on a copy of the real data | Every page opens, and the totals at its head equal a plain count in the database | By hand before a release, with `COWORKER_CHECK_DB` |

A browser test starts the real server on a free port with a database, a home folder, and session records of its own, and opens Chromium through Playwright, a library that drives a browser. The expected figures are counted by hand from that data, so a number that is off by one fails. A test also fails on any error in the browser's console and on any request that fails. The live tests change a session's record while the page is open and wait at most five seconds for the page to follow. This implements PRD-CT.

No test touches the developer's own files. `tests/conftest.py` gives each test its own folder of live records, graph, backups, and circuit breaker. Until 2026-12-14 the live records were left out of this: a run of the tests, also the scheduled harness check, marked the developer's open sessions as ended. The board still showed them as running, but a session that waited on a choice lost the choice until its next event.

## DSGN-CQ — Files as tiles, progress as bars

A row shows the files of a session as tiles, in the way a game shows its items: each kind has a color and a sign of its own, so that it is found by its looks and not by reading. From top to bottom stand the rule file, the spec documents, the counts of decisions and questions, the bar of the tasks, and the bar of the tests. A tile gives the number of lines and opens the file itself (DSGN-CR).

| Kind of file | Color | Sign |
|---|---|---|
| `CLAUDE.local.md` | yellow | shield with a mark in it |
| PRD, proposal | blue | target |
| design, synthesis | lilac | pen |
| implementation plan, monitoring plan | mint | checklist |
| test plan, verification | green | flask |
| decision log, judgment log | orange | signpost |

How a file stands is shown by the edge of its tile and not by its color. A full edge means that the file exists. A dashed, colorless tile with "none" means that it does not, so a missing document is seen as an empty place. A yellow dot means that the document was changed after its page was built. The five places of a software spec are always drawn; a research feature shows only the documents it has, and a `spec` document has a tile of its own with the look of the design.

Each bar has one stretch for each state, as long as its share: green for done or passed, blue for in progress, red for failed, dark for to do or not run, and striped for tasks and tests without a mark. The words above the bar have the same colors. The stage of the feature has a color too. Lilac and mint are not in Benjamin Blue; they were added because the theme's other colors do not tell this many kinds apart. This implements PRD-CU.

## DSGN-CR — The tiles open the files on the disk

A tile opens the Markdown file itself in a side panel over the right half of the window, as it is on the disk at that moment (ARD-DA): `CLAUDE.local.md` and each document of the spec. Most changes are made in Markdown, and the HTML pages are built later or not yet at all.

The panel drifts in from the right edge, has a half see-through ground, takes the height of the window and half its width (nearly all of a narrow one), and scrolls the file inside it. Escape, its close button, or a click beside it closes it, and the focus goes back to the tile. A click with a key held, or a middle click, still opens the file in a window of its own; there the page has the bar of DSGN-CA, and in the panel it has none.

A browser does not open a `file://` address from a page that came over `http://`. The server therefore reads the file and shows it formatted at `/local/<name>/<path>`, where the name is that of the checkout as in DSGN-CK. The full path on this machine stands at the top of the page, can be selected with one click, and is also the tooltip of the tile. When a document has several parts, the page lists the other files of its folder.

The server shows only the two rule files at the top of a checkout the board has named, and the Markdown files below its `docs` folder. A path or a link that leads out of the checkout, or to a file of another kind, is not found. HTML inside a file is shown as text, and the page may load and run nothing. The address needs the same login as the rest of the dashboard. This implements PRD-CV.

## DSGN-CS — What a script ran stands apart

Scripts and tests start many short sessions, and among them the user's own are hard to find. The board leaves those out and says under it how many there are, with a button that shows them. The Session history does the same with a link, and keeps the choice in the address. This is the answer of QUES-CI, built on 2026-12-14. The figures leave them out as well: every endpoint that takes the filters, and so the Overview, Insights, Tools and skills, Files, Projects, and the choices in the filters, counts the user's sessions only. On 2026-12-14 the database had 39 sessions of that day, of which 3 were the user's, and the eight latest sessions of the Overview were all tests. The Overview says how many are not counted and links to them. Memory, Rules, Data health, and Evolution take no filters and count everything.

| A session is | When |
|---|---|
| A trial | Its folder is `/tmp`, the system's temporary folder, or below one |
| A script's | Claude Code marks it as started by a program (`entrypoint` is `sdk-cli` on the first and on the last marked line of the transcript), and it holds at most one prompt |
| The user's | In every other case, also when the transcript is gone or the mark cannot be found |

The limit of one prompt is there because another program can pass on what the user says. Two such sessions were in the owner's data on 2026-12-14, in `franklin` with 4 prompts and in `stock` with 64. A session that a script began and the user went on with is the user's, by its last mark. On that day the rule set 47 of 503 sessions apart.

Only the first and the last 64 KB of a transcript are read, and again only after it has grown. The code is `dashboard/scripted.py`. The two session endpoints give `by_script` for each session; `/api/v2/sessions` and `/api/v2/pulse` also give their number. The endpoints with filters take `scripted=true` to count them too (`Filters` in `queries_v2.py`). Finding them costs about 8 ms for 519 sessions.

## DSGN-CT — What the Memory page judges

A verdict on the Memory page, which the Overview repeats when it is bad, must say how things stand now. Four of them did not (found 2026-12-14):

- **Capture.** The page gave the share of failed attempts of all time: 133 of 462, or 29%. A failed attempt is tried again, and all 14 sessions with a failed attempt got through later (`~/.coworker/memory/audit.log`). The verdict now counts the sessions where every attempt failed. The attempts and the day of the last failure stay in the Capture section.
- **Handing over.** The page counted the lessons in the memory block of `~/CLAUDE.local.md` and reported 0. Nothing fills that block at session start. A new session gets its notes from `~/.coworker/memory/feature-notes/`, through the SessionStart hook ([memory platform, DSGN-E](../../memory-platform/design/memory-platform-design.md)). The page now lists every active feature with the number of notes its sessions are given, five at most, and says why a feature has none: it names no project to search, nothing was saved yet, or nothing matched. The old block is mentioned only when it holds something.
- **Session summaries.** The page said that 28 sessions have a summary, and each of these sessions said "No summary yet". The 28 rows are notes for later sessions, which `coworker knowledge summarize` wrote on 2026-07-26 (UTC) into the same table. A summary is now the one a session's row shows ([session page](analytics-dashboard-design-session-page.md), DSGN-G), and the notes are counted apart. Sessions from before 2026-12-14 have one only when it was asked for (DSGN-CY), so few of them are no fault, and the Overview does not report it. The list of fields is gone: no code writes five of the nine. Data quality counts the same way.
- **The total of sessions.** One sentence counted 82 of 598 sessions, the next 33 of 458: the first held what a script ran (DSGN-CS), and 7 sessions that are not in the database. Every figure on the page now counts the same sessions. The bars at the top compare sessions only: recorded, produced lessons, looked memory up. The number of stored lessons, 2,735, stood among them and was the longest bar; the scale was a square root to make room for it, and is plain now.

This implements PRD-B.

## DSGN-CU — What the Evolution page counts

The page answers whether the skills that agents wrote are of use. Until 2026-12-14 four of its figures said something else:

| Figure | Was | Is |
|---|---|---|
| Sessions that reused one | Sessions that loaded any skill: 29% | Sessions that used a skill an agent wrote, as `skill_reuse_rate` is defined in the [self-evolving-agent PRD](../../../../self-evolving-agent/prd/self-evolving-agent-prd.md): 0.8% |
| Evolution score | 5 points for each active skill, used or not: 76 | 5 points for each active skill that a session used, and up to 40 for the reuse rate: 5 |
| Uses, last used | Written once in `usage.json` when the skill was made | Read from the recorded sessions: loads through the Skill tool and typed commands |
| Drafts awaiting review | Every draft on the disk: 202 | Those without a decision: 135. The 67 that expired after 30 days are folded below them |

A skill an agent wrote lies in `~/.coworker/skills`, which no Claude Code session reads. The page says for each skill whether it is also in `~/.claude/skills` or `~/.claude/commands`. On 2026-12-14, 12 of the 13 active ones were in neither, so no session could use them. Approving a draft writes a command that gives a session the description of the draft, which is all a draft holds ([core CLI](../../core-cli/design/core-cli-design.md)); the page says so.

The bars of every page take the color of their tone again: green, red, and yellow had been lost under a later rule of the style sheet. This implements PRD-B.

## DSGN-CV — The knowledge graph

`graph.html` draws `GET /api/graph` on a canvas, without a library. The Evolution page opens it in a frame.

| Part | Rule |
|---|---|
| Points | All of them, in space. Dragging turns the picture, the wheel zooms. Points of one group start side by side, linked ones pull together, and after 180 steps the picture rests; from then on it is drawn only when the user moves it |
| Color | By kind: code, document, session, decision, concept, as the [graph spec](../../../../self-evolving-agent/spec/memory-graph-spec.md) §7.2 asks. The legend counts each kind, and says of which day, repository and commit the code is, or that the date is unknown and how to read it again |
| Names | The points with the most links are named. A name that would lie on another is left out; zooming in shows more |
| A click | Dims the rest, and lists the links of the point, the strongest first. Each of them can be clicked in turn. Under the graph stand the sessions the point comes from, each to be opened. Points stored before 2026-12-14 do not name theirs ([memory platform](../../memory-platform/design/memory-platform-design.md), DSGN-B) |
| Weak links | Links whose weight fell below 0.3 are hidden until a box is ticked (§7.2); the box appears when there are any |

Names come from documents and sessions, which anyone can have written. They reach the page as text, never as HTML: until 2026-12-14 a name with a tag in it ran in the dashboard. This implements PRD-CW.

## DSGN-CW — Whether asking memory helps

The owner asked on 2026-07-28 (session `0af535af`, 01:35) to judge the memory by three things: what is found and what is not, the tokens it saves, and the time of a turn by model. The older [graph spec](../../../../self-evolving-agent/spec/memory-graph-spec.md) §9 let the model that writes the lessons report this into the table `graph_queries`; nothing ever wrote to it. The figures now come from the calls themselves, so no model judges its own work.

| Figure | Rule |
|---|---|
| A lookup | A call of a memory tool, or a command line that runs `coworker memory search` or `query`. A script or a help text that only mentions the command is none: 27 of 177 were none on 2026-12-14. The rules are in `analytics/lookups.py`, and the Tools page uses them too |
| Found, nothing | Read from the answer. The importer keeps the result of a lookup, up to 30,000 characters, and of no other call that worked. Found means that something came back; nobody judges whether it fitted the question, and the page says so. Where the transcript is gone, the answer is "not recorded" and counts for neither |
| Enough | Something was found, and after it the agent read and searched no file until the user's next prompt |
| No answer | The questions memory had nothing for, with the number of files opened after each and the project searched. A project name without any note is marked: the question was never really asked. All six on 2026-12-14 were of this kind. A row opens its session, over what the knowledge graph holds on the question today (`GET /api/v2/memory/graph-answer?q=`) |
| A turn | A prompt the user wrote and the work until the next one. Gaps over 30 minutes are idle time. Turns without a tool call are left out |
| Tokens of a turn | The sum over the replies in it: written is the output; read is the input with the cache, where the text of the session counts again with every reply. Turns whose replies are not stored are left out. What a sub-agent did counts in the turn it ran in |
| The model of a turn | The one that gave the first reply in it, since a session can change its model; without a stored reply, that of the session |
| With and without a lookup | The median time, tool calls and tokens of both kinds, for each model with five or more turns that asked memory. The page says that the two are different tasks, and that a difference proves nothing |

Sessions a script ran stay out (DSGN-CS). In a session, each prompt shows how long it was worked on, by the same rule. `GET /api/v2/memory-roi` gives this under `recall`, and `/api/sessions/{id}/timeline` gives `seconds` with each prompt.

The importer stores one row for each reply in the table `replies`; added up, they give the totals in `session_stats` ([analytics listener](../../analytics-listener/design/analytics-listener-design.md), DSGN-C). A turn of Claude Code is cut by the order of the transcript, and one of OpenCode by time, because OpenCode numbers its calls apart from its messages.

Whether the points of the graph answer the question is left to the reader: the search always returns the closest ones. This implements PRD-CX.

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

One file per session, `~/.coworker/analytics/status/<session>.json`, holds the last figures and their time. Each drawing of the status line replaces it, and it stays after the session has ended. The page reads it every three seconds with the rest of the row. A figure that was not given is left out of the row and is never shown as zero.

Claude Code counts the cost and the lines for one run of its process. When a session is resumed, the counter can start again from zero or go on. That is inferred from its own notes in `~/.claude.json`, which hold the cost of one session per project; no resume was watched. The file therefore keeps the figures of this run apart from the sum of the runs before it, and shows both added up.

| What comes in | What happens |
|---|---|
| A new run, and a counter is lower than before | The last figures of the run before are added to the sum |
| A new run, and no counter is lower | The counter went on; nothing is added |
| The same run, and a figure is lower | The figure before stays: this drawing is older and finished late, or a new run has not been recorded yet |
| A cost the script worked out itself | It covers the whole transcript, so it stands alone |

A run is told by the process that the `SessionStart` hook records. A run that begins anew and passes the last figure of the run before in its first drawing would be taken for one that went on; its first figure is near zero, so this is not expected.

The tokens in the context still come from the transcript, which also tells of a compaction; only where the transcript has none yet do the status line's stand in.

Where the database has another cost, the status line's is shown, because the database is brought up to date only after a reply (ARD-CN). The import puts the status line's cost into the database, so the totals and the sort by cost have it too. Sessions from before this was installed have no cost; a transcript carries no price, and nothing is estimated. The branch, the last commit, and the changes not yet committed are in the status line too and are not stored: they belong to the folder and not to the session. The Live page reads the branch from the folder itself (DSGN-DB). This implements PRD-H.

## DSGN-CY — The summary is written when a session ends

The `SessionEnd` hook starts one process in the background that outlives the terminal. After it has imported the chat, it runs `coworker analytics summarize-session`, which writes the outcome and the offers of DSGN-G and DSGN-L. The user waits for nothing. `~/.coworker/logs/summaries.log` gets one line for each session: that it was summarised and by which model, that there was nothing to summarise, or why it failed. The line never holds text of the session.

| Case | What happens |
|---|---|
| A session with prompts ends | It is summarised |
| It was resumed and ends again | It is summarised again when it has new messages, and the new summary replaces the old |
| Nobody wrote in it, or a script ran it (DSGN-CS) | Nothing is sent |
| The key is missing, or DeepSeek fails | The stored summary stays, the log says so, and the button of DSGN-H is still there. For a killed session the end of the next one tries again, within the 48 hours |
| The terminal was killed, so no hook ran | The end of the next session finds it and summarises it: a session of the last 48 hours whose process is gone, at most three at a time |

Whether the process of a session is gone is known from the record its `SessionStart` hook made. Without that record nothing is assumed, and the session is summarised only on request. Older sessions are not summarised by themselves, because hundreds would be sent at once.

What is sent is that of DSGN-G, the prompts and the first sentence of each reply, without known forms of keys and passwords. Only DeepSeek is asked. This implements the part of PRD-I that says when.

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
| 0.40 | 2026-12-26 | Terms: the running list leaves out teammates in panes, and the server adds them (0da6bd21, 9e246e2e, walter-worker-swarm) |
