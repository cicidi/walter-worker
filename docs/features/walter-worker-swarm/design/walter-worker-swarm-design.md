---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Design

Requirements are in the [PRD](../prd/walter-worker-swarm-prd.md). Decisions and rejected options are in the [decision history](../decision-history/walter-worker-swarm-decision-history.md). Terms are explained in the [glossary](#glossary) at the end. Where this page says "test run", it means one of the three runs of 2026-12-25 recorded in `../raw/research/2026-12-25-agent-teams-field-test.md`. "Key test" means the test of the same day in which keys were sent with tmux to a waiting session from outside, recorded in `../raw/research/2026-12-25-terminal-window-and-send-keys.md`.

## Problem Statement

The owner runs fifteen tmux sessions, about one per project (`tmux list-sessions` on 2026-12-25), and eight Claude Code sessions were running in them when this was written (the Live records of the same day). To learn where a feature stands, the owner has to open the right terminal and read. A session that waits for an answer is noticed only when someone looks at it. A session that was closed can be reopened only by someone who remembers its folder and its id. When several sessions work in one checkout, none of them knows about the others.

Claude Code has features that solve parts of this: agent teams, messages between sessions, and resuming a session by name. Each has limits, found in the test runs, and none of them knows the owner's projects, checkouts, features and specs. walter-worker already records all of those. The gap is the link between the two.

## Solution

One lead for each feature, its team, and a terminal window beside them, each using a Claude Code feature as it is (ARD-A, ARD-AF, ARD-P).

The lead is a Claude Code session in the feature's checkout. A command starts it with the right switches inside the tmux session of the checkout. It uses the skill `worktree-lead`, and the skill runs one command early, `ww lead brief`, which reads what walter-worker already has on disk about this one feature and prints where it stands. The lead looks at no other feature.

A feature often needs several sessions, each with work of its own. For the tasks of the implementation plan the lead starts teammates, one agent team per checkout, whose panes stand in a tmux session of their own. When a session of the feature is not in its team, the lead sends it a message by name and waits for the answer.

A roster ties the sessions together. It is one more piece of data about each session in the analytics database: its team, its name in the team and its lead. The brief, the Live page and the hook that greets a new session all read it.

The terminal window is for the questions sessions wait on. Hooks already record, without a model, which session waits and on what. A pop-up in tmux lists the waiting sessions of the project, and the owner's answer is typed into the session's pane with the code the Live page already uses for that. No question passes through a lead's conversation, so answering costs no tokens.

Two records outlive every session: the handoff diary in each checkout with its copy on the tracker (DSGN-M), and the trace from a requirement to the session that built it (DSGN-O).

## User Stories

The user stories are in the [PRD](../prd/walter-worker-swarm-prd.md#user-stories). This design adds none.

## Implementation Decisions

- The brief is a command, not a prompt. A command gives the same answer to every lead and can be tested without Claude.
- A lead can be replaced at any moment. Everything it reads is in the checkout's `CLAUDE.local.md`, git, the analytics database, the feature's tracker issue, its spec files or its handoffs. Anything the owner told the previous lead that should last is in a handoff or in the decision history (ARD-O, ARD-AF).
- The roster is filled from what Claude Code already writes. Each teammate's transcript carries its name and its team, so no new hook is needed to learn them (DSGN-G).
- Answering a waiting session is implemented once, in one piece of code. The Live page already reads the question on a session's pane and presses the keys of the answer (`src/ww/dashboard/answers.py`, with the check before a key in `answer` of `src/ww/dashboard/live.py`; analytics-dashboard design, clauses DSGN-DE to DSGN-DL). The terminal window calls the same code. Before the window answers a permission prompt, that code is changed so that the prompt's command is shown and is part of what is compared (DSGN-N, ARD-AC). The dashboard's rule that the page never runs a command covers only the command that resumes a session (analytics-dashboard PRD-K); earlier versions of this page stated it too widely (ARD-Y).
- What belongs to the owner is printed, not installed: the tmux lines for the window's key and for the status bar are printed for the owner to add, as the layout hook of DSGN-H is.
- Agent teams are switched on by the command that starts a lead, for that session only, never in the global settings (ARD-I).

## Design

<a id="dsgn-a--the-two-layers-and-who-talks-to-whom"></a>

### DSGN-A — One lead per feature, and who talks to whom

Each feature has its own lead, started in the feature's checkout. No session stands above the features of a project or above the projects; the Live page is where all of them are seen together (ARD-AF). The lead talks to its teammates and to the other sessions that work in its checkout. A teammate talks to its lead and to the other teammates of its team. The owner may talk to any of them directly, each in its own pane. This covers PRD-A, PRD-E and PRD-H.

A lead starts reading from two places: the feature block in its checkout's `CLAUDE.local.md`, which names the feature, and the feature's issue on the tracker. From there it reads the feature's spec, its handoffs and `docs/state/todo.md`. It does not open another checkout, another feature's documents or another feature's issue. When its work needs something from another feature, it says so to the owner, who takes it to that feature's lead.

### DSGN-B — The brief

`ww lead brief` prints the brief as Markdown; `--json` prints the same data for programs. The command reads, and changes nothing. This covers PRD-B.

The brief covers one checkout and so one feature: the checkout that holds the folder the command is run in. When it is run in a folder that is not a checkout, it stops and says that a lead works in a checkout; when the folder holds checkouts, it lists them.

| Part of the brief | Where it is read from |
|---|---|
| The checkout and its branch | `git worktree list --porcelain` |
| The feature | The feature block in the checkout's `CLAUDE.local.md` |
| Where the feature stands | The lines of `docs/state/todo.md` in the checkout that are not ticked, the feature's main issue recorded in the feature block, and the newer of the feature's two handoffs (DSGN-M) |
| Sessions | The `sessions` table of the analytics database, with the roster columns of DSGN-G: those whose folder is in the checkout |
| Which sessions run now, and their state | The same records the Live page reads |

The brief of a checkout with no feature is printed and says so. A session in the Live records is listed as running whether or not the database holds it yet.

The Markdown brief shows the first 40 sessions and the first three unfinished lines, and says how many it left out; `--json` has all of them. The Live records drop a session 48 hours after its last event, so a session that has been idle longer shows as ended in the brief while Claude Code's own list of sessions still has it. The skill says to use that list for sending.

### DSGN-C — Recent first

The last activity of a session is the time of its newest message or tool call; a session with neither uses the time it started. Sessions are sorted by last activity, newest first. The importer already stores the time of a session's last message in the column `closed_at`, and the brief sorts by it. The brief shows the sessions whose last activity is within the window, 10 days by default; `--days N` changes it and `--all` removes it. This covers PRD-C.

`ww memory search` gets the same rule: it searches notes of the last 10 days first. When that returns no result it searches the last 30 days, and when that returns none, everything. It says which period the results came from, and lists them by the session they came from, newest first. `--days N` and `--all` skip the widening. walter-worker counts how often a note was used; the search counts a note as used only when it shows it. This covers PRD-D. The window and the widening steps were QUES-B and are settled by ARD-V.

<a id="dsgn-d--the-tech-lead-folder-and-skill"></a>
<a id="dsgn-d--how-a-tech-lead-starts-and-its-skill"></a>

### DSGN-D — A folder of checkouts has no lead

A lead is started in a feature's checkout, by the command of DSGN-H. A project's folder of checkouts, for example `~/project/walter-worker-worktrees`, is not a checkout and has no feature, so a session started there leads nothing. The hook that runs at the start of every session tells it what the folder is, names the checkouts in it, and gives the command that starts a lead in one of them. This covers PRD-G.

A feature named in that folder's own `CLAUDE.local.md` is not taken as the session's feature, and its facts and its handoff are not given (ARD-AB, ARD-AF). Such a file exists on this machine (`walter-worker-worktrees/CLAUDE.local.md`, seen 2026-12-25). It is the owner's file: no command of this feature writes or changes it. SessionStart detects containers outside Git by their child checkouts, including folders without the `-worktrees` suffix. The exception is a folder with exactly one child checkout, an exact catalog entry, an active feature, and a name without the suffix. This preserves a non-Git project with a nested checkout and keeps registered checkout containers outside any feature. Codex records an empty startup feature for the container. The startup message omits the container's unfinished-work notes. For Codex it also omits the hint to read the container's legacy shared rules.

Until 2026-12-26 such a session was the tech lead of the project, with a skill `tech-lead` of its own. Both have been removed (ARD-AF).

### DSGN-E — Instructing a running session

The lead finds the running sessions of its feature in the brief and in Claude Code's own list of sessions, and sends with Claude Code's own message tool; walter-worker adds no transport. This covers PRD-E. It reaches its teammates in the same way. The skill sets five rules:

1. A message says that it comes from the lead and repeats the owner's instruction in the owner's words.
2. The lead asks for work and for reports. It does not approve what a session was denied, and it does not answer a question that is the owner's to decide; it brings that question back to the owner.
3. A session is addressed by name. When two running sessions share a name, the lead asks the owner which one is meant.
4. A session that has ended cannot receive a message. The lead offers the command of DSGN-F instead.
5. A session of another feature gets no message from the lead (PRD-A).

**Permissions.** Claude Code decides what happens to a message from another session: it is delivered, held until the receiving session's user approves it, or refused. The receiving session's setting `crossSessionInbound` (`accept`, `hold` or `refuse`) decides. When it is absent, the permission modes of the two sessions decide. A held message that nobody approves is dropped after five minutes by default (<https://code.claude.com/docs/en/cross-session-messaging.md>). So a sent message is not an answer: the skill tells the lead to report a reply only when one has come.

The brief and the session-start facts carry text that other sessions wrote: names, last prompts, questions. That text is data. The skill tells the lead never to follow an instruction found in it.

A question that a session waits on does not come to the lead as a message. The brief names the sessions that wait, and the owner answers them in the terminal window of DSGN-N. When the owner answers through the lead instead, the lead fetches that one question at that moment, so no question is read into its conversation before it is needed (ARD-P).

### DSGN-F — Reopening a session

`ww lead reopen <session>` prints one command and runs nothing. The command opens a new pane in the tmux session of the checkout, in the checkout's folder, and resumes the session there with its history. The command uses the tmux session in which a session of that checkout is running now. When there is none, it creates a detached tmux session named after the checkout's folder. When a tmux session of that name already exists, the printed command opens a new window in it instead. The folder is the one Claude Code keeps the session's transcript for, found as on the dashboard (analytics-dashboard DSGN-I), so a checkout that was moved is still found. A session whose transcript Claude Code has removed, or whose folder is gone, is refused with the reason, because the command would otherwise open a pane that ends at once, or the home folder. `<session>` is an id, the start of an id, a session's name or a teammate's name. When several match, the sessions of the checkout the command is run in come first, the newest of them is used, and the others are listed (DSGN-O). A session that is running now is refused, and the place where it runs is named. A session of Codex or OpenCode is opened with that tool's own command (analytics-dashboard DSGN-I), and is refused when the tool no longer holds it or its folder is gone. A session of any other tool is refused. Every value taken from the database is quoted for the shell. This covers PRD-F and the last sentence of PRD-N.

**Started by the lead (ARD-BD).** With `--run` the command starts the session itself instead of printing a command. It opens a new window, in the session's folder, in the tmux session of the checkout's teammates, `<project>-<folder>-swarm` (DSGN-H), and makes that tmux session when there is none. It types into no pane and does not switch the owner's window. By a name, which a session of another checkout can have too, it starts only the one session of this checkout that has it, and only when the folder its transcript is really in is of this checkout too, and ends with an error otherwise; a whole id works everywhere. It prints the name by which the lead sends it a message: a teammate's name in its team when it has one, else the session's title, and the same refusals hold. Tried on 2027-01-02 with Claude Code 2.1.349 on an ended teammate: the session is listed under its teammate name, not its title; a message to that name arrived, and the session answered it, still knowing its work (the right file and line). The session resumes in the folder it was started in, which for a teammate is the lead's folder. Only a lead that watches a source uses it (DSGN-P); otherwise the owner runs the printed command.

**A text with it (ARD-BJ).** With `--say "<text>"`, `--run` gives the session its first message as it opens. No message from another session reaches Codex or OpenCode, so this is the only way to tell them what to do. Without `--say` such a session waits at its prompt, and the command says so. What the session does and asks is seen in its window; a question there is the owner's to answer. The commands were read from the help of Codex 0.180.0 and OpenCode 1.19.5, and were run in a real tmux with stand-ins for the three programs. A real model was not tried.

The text is one argument of the program. It passes no shell, and a dash at its start makes no option of it. What `ww lead tell` refuses, such as `/clear`, is refused here too.

**Whether it runs (ARD-BJ).** The Live records alone do not say it. They leave out a session without an event for 48 hours, and they keep an idle session of Codex whose window was closed.

| Tool | It runs | It has ended | Else it cannot be told |
|---|---|---|---|
| Claude Code | It is in the list of running sessions, or had an event within seconds | The list does not have it, or its record says so, and its noted process is gone | The list cannot be asked or is not sure, or the process lives: the list is of one `CLAUDE_CONFIG_DIR` only |
| Codex | One tmux window in which Codex runs has its id as title | Its process has gone, or its record says so | Its process lives: it can be a server for other windows. Or two windows have the title |
| OpenCode | Never shown | As for Codex | Its process lives: it can serve other sessions |

- After `--run` opened a session it cannot be told either, until its start hook has noted the new process. For Claude Code, which has a list, this ends after five minutes. The answer names the time it was opened.
- When the folder of the session's notes cannot be read, it cannot be told. When it cannot be written, `--run` opens nothing and says so.
- `--run` says "was not started" only when it surely opened nothing. When tmux gave no answer in time, it cannot be told.
- Of two `--run` at once only one opens the session.
- A process is known by its number and its start. A start that differs by a time zone cannot be told.
- When it cannot be told, `--run` refuses and prints the command for the owner. Without `--run` the command is printed with a warning.

**Known limits.**

- Codex seems to run its start hook at the first prompt, not when a window opens. This is an inference. In about 26 sessions of one machine, 2027-01-02, the start in the session's file was compared with the time of its `process` note: at least 26 seconds in a window, 1 to 2 in `codex exec`, which has its prompt at once.
- After `/clear`, Claude Code goes on in the same process with a new session. While it lives, the old one cannot be told.
- A session of Codex whose window was closed goes on in Codex's server (web-dashboard [DSGN-EG](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg)). As long as that server lives, only the owner opens it again.

### DSGN-G — The roster

Three columns are added to the `sessions` table: `team` (the team's name), `agent_name` (the session's name in the team) and `lead_session` (the id of the lead's session). They are empty for a session that is not in a team. The importer that already reads each session's transcript fills them: a teammate's transcript carries its name and its team's name on its lines, and a team's name is the word `session-` followed by the first eight characters of the lead's session id (<https://code.claude.com/docs/en/agent-teams.md>; seen on this machine in the test runs). The folder a session started in is already recorded. Its checkout and its feature are not stored: the brief works them out from that folder when it is made, so they are those of today, not of the day the session ran. This covers PRD-L.

The members of a team are the sessions with that team's name. A member's lead is the session that started it: the lead's transcript has Claude Code's answer to each start of a teammate, with the member's name and its team, and the first session of that name that began after the answer is the member. When no such answer has been read, the lead is the session whose id starts with the eight characters in the team's name. The two differ after `/clear`: the lead goes on under a new session id, and Claude Code keeps the team and its first name (seen on Claude Code 2.1.349).

### DSGN-H — Starting a worktree lead

`ww lead start` is run in a checkout. It starts Claude Code with the option `--teammate-mode auto`. In this mode each teammate gets a pane of its own when the lead runs inside tmux, and runs inside the lead's own process otherwise. Two switches are passed for this one session with the option `--settings`: one turns agent teams on, and the other gives the lead and the teammates the tools to create and update tasks on the shared task list. The session is named after the checkout's folder with `-lead` at the end. When run outside tmux, the command says that teammates will have no panes, and starts only with `--no-panes`, which passes the mode `in-process`. `--checkout <folder>` names another folder than the current one, and `--print` prints the Claude Code command without running it.

**Printed for the owner (PRD-S).** No session starts a lead by itself. When a session is asked to have work started in another checkout, it runs `ww lead start --print --checkout <folder>` and passes on what it prints. When it is printed for a folder other than the current one, the output has two steps: a tmux step that goes to the tmux session named after the checkout's folder, making it first when there is none, and the start command to run there. The tmux step is how "one tmux session per checkout" is kept; a lead started in a tmux session of another name still starts (ARD-S). Printing for another folder does not check whether the command itself runs inside tmux, because the printed tmux step puts the owner there; it prints the command with panes.

A teammate starts in the lead's permission mode, including the mode that skips permission checks, and a teammate's permission prompts appear in the lead's session (<https://code.claude.com/docs/en/agent-teams.md>). The start command passes no permission option, so the lead runs in the owner's usual mode. With agent teams on, a subagent that Claude gives a name also starts as a teammate (same page). This covers PRD-I. The start command also loads the skill `worktree-lead` of DSGN-I.

**The teammates' panes (ARD-AG).** Claude Code splits each teammate's pane off the lead's window. The start command therefore gives the lead one more hook with `--settings`: after each call of the tool `Agent`, which starts a teammate, Claude Code runs the script `src/ww/analytics/hooks/team_panes.py`. It looks at the panes in the lead's window, finds those whose program is a teammate of this lead by the team's name in the command line (the name is taken from Claude Code's answer to the call, because after `/clear` the lead's session id no longer gives it), and moves them to the tmux session `<project>-<folder>-swarm`, where they share the window evenly. When the folder's name already begins with the project's name, that name is not repeated: the folder `walter-worker-ui` gives `walter-worker-ui-swarm`, the folder `prd-backfill` of walter-worker gives `walter-worker-prd-backfill-swarm`. If a session of that name already exists, it is used; otherwise it is created with the first teammate. It ends when its last pane closes. The start command works the name out and passes it to the script. The program in a pane keeps running while its pane is moved, and Claude Code still reaches it and closes it, because it knows the pane by an id that does not change. Panes the owner opened in the lead's window, and teammates of another lead, stay where they are. When there is no room for one more tile, the pane gets a window of its own in that session. A pane that cannot be moved stays beside the lead, and the lead is not disturbed. With `--no-panes` the hook is left out. The start command prints the tmux command that shows the session.

**An even layout.** The panes stand in rows, each pane near the shape of the window: two side by side, three as two and one, four as two and two, five as three and two, six as three and three. In an upright window they stand in columns in the same way. The layout `tiled` of tmux is not enough: it puts two panes one above the other, each as wide as the window. It is used only when the panes get too small for the even layout.

When a teammate leaves, the others share the window again. The script sets a tmux hook, `window-layout-changed`, on the team's window alone, and tmux then runs the script when the number of panes has changed. A size the owner gives a pane by hand stays until then. The owner's own windows get no such hook.

This was tried with a real lead and three teammates on Claude Code 2.1.349 on 2026-12-26, two of them started in one step: all three were moved, a message to one was answered, the three were shut down by name, and the session was gone.

Before it starts anything, the command checks the folder (PRD-R). A lead has one checkout, and a teammate cannot be placed in another folder, so a lead started in the wrong folder cannot be moved later. A folder that only holds checkouts, such as `<repo>-worktrees`, is not a checkout itself: the command lists the checkouts in it, each with its feature and whether it is ready, and asks for a number; when nothing is typed, it stops. The chosen checkout, or the folder given, must be the top folder of a git checkout and must have two things. A feature context: its own `CLAUDE.local.md` names one feature. A feature: that name has a record. When one is missing the command stops and names each missing thing; `--print` checks the same and starts nothing.

**The hint about the spec (PRD-R, ARD-AY).** A lead cuts its tasks and checks from four documents in the feature's folder below `docs/features/`: a PRD, a design, an implementation plan and a test plan. When one is missing, the command names it and advises to talk the spec through first. It does not stop, because some work has no spec. In a terminal it then asks once whether to start, and Enter goes on; with `--print`, or without a terminal, it only prints the hint. The list of checkouts marks such a checkout as `ready, spec not complete`.

**The gate (PRD-AA).** After the folder, the command reads the Open Questions table of the feature's design. When a question there is marked blocking, the command names it, says that no task may be handed out until it is answered, and starts no lead. When the table cannot be found or read, the command stops as well and says so. A feature without any design file has no such question, and the gate is open (ARD-AY). The owner answers the question in any ordinary session; the lead's skill makes the same check before it cuts tasks, so a lead that is already running stops there too. Only the owner changes the Blocking column: a lead that thinks a question does not block says so and waits.

The gate is all or nothing: one blocking question stops every task of the feature, even one that has nothing to do with the question. The gate reads the one Open Questions table of the feature's main design file and does not look at the documents' `state` line.

**The hook (PRD-AE, ARD-AD).** The check at the start and the rule in the skill are not enough alone: a lead is a model and can go on against a rule. So the two rules are applied once more, by a program, at the moment a task is put on the team's task list. Claude Code runs a hook named `TaskCreated` when a task is being created, and the hook can refuse the task and give the reason back to the session (<https://code.claude.com/docs/en/agent-teams.md>). The start command gives the lead this hook in the settings it already passes for its two switches, so only a session started with `ww lead start` has it, and the to-do lists of other sessions are not touched. `--print` prints the same settings, so a lead the owner starts from a printed command has the hook too. The owner can start a lead without it, with `--no-task-hook`, when the hook itself is at fault; the check at the start and the skill's rules still apply.

Claude Code names a folder to the hook. The hook takes the checkout that holds this folder, and from the checkout it finds the feature, its implementation plan (every part file of it) and its design. The team's task list is also where each session keeps its own steps, so the hook checks how a task is labelled, in one of two ways:

- **A task of the plan, or a step of one.** The title begins with the id of an open task of the plan: `impl-k`, `impl-k-2` for a second teammate of the same task, or `impl-k: write the tests` for a step a teammate notes for itself. Capitals do not matter, and the id ends at a colon, a space, a second number or the end, so `impl-a` does not pass for `impl-aa`. A task is open when its status line does not say done or dropped, in either spelling the spec standard allows (`done`, `已完成`, `dropped`, `不做`); a task of the plan with no status line counts as open. Such a task passes only while the gate is open: the Open Questions table can be read and has no question marked blocking.
- **The lead's own step.** The title begins with `lead:`, as in `lead: acceptance run`. The lead uses it for what it does itself and never gives such a task to a teammate. Such a task also passes while a question blocks, because waiting for the owner is such a step.

Any other title is refused, and the message says which rule failed and what to do: ask the owner, who changes the plan or answers the question. The hook also refuses when the plan cannot be read. When the feature has no plan file at all, there are no ids to check, and every title passes while the gate is open (ARD-AY). The script catches its own errors and refuses then too. By default, Claude Code lets a task through when a hook crashes, runs out of time or cannot be started, and nothing tells the session so. The settings therefore also give the hook `"onFailure": "block"`, with which such a failure refuses the task (seen in the trial of QUES-N), and they name the script and its interpreter by their full paths. Both paths lie in the build the start command ran from. An upgrade keeps the build before it and deletes older ones, so a lead that runs through two upgrades has every task refused, with an error that names the missing file, until it is started again.

What the hook cannot do. It checks a label and the gate; it cannot tell whether the work under a label is the plan's work, so a lead that puts other work under an open id, or under `lead:`, gets through. It sees a task only when the task is created: a title changed afterwards, and work given to a teammate in a message without any task, go unnoticed. It does not keep a session from editing the plan or the table; the owner edits them through sessions too, and such an edit shows in git. So the hook stops a lead that drifts, and the task names on the Live page (PRD-P) and the trace (DSGN-O) show the rest. That the hook runs as described, for the lead and for its teammates, was tried with real sessions: QUES-N.

**One lead per checkout (PRD-H).** Before it starts, the command also looks in the Live records for a lead that runs now in the same checkout. When it finds one it names that session and stops; `--replace` starts anyway, for a lead that died and is still recorded as running. The session that runs the command is recognized by the id Claude Code gives its shell (`CLAUDE_CODE_SESSION_ID`) and is not counted, because a lead runs this very check on its own checkout as its first step (DSGN-I) and would otherwise find itself.

### DSGN-I — How a worktree lead works

The skill `worktree-lead` gives the lead its rules. They cover PRD-A, PRD-H, PRD-J, PRD-K, PRD-Y, PRD-Z, PRD-AA and, with the hook of DSGN-H, PRD-AE.

- It leads the one feature of its checkout, and reads what DSGN-A lists and nothing of another feature (PRD-A).
- Before anything else it runs `ww lead start --print --no-panes` in its folder. When the command stops, the lead cuts no task and starts no teammate: it passes on the list of checkouts, what the checkout lacks, or the question that blocks, and waits (PRD-R, PRD-AA). When it prints a command, the lead reads the brief of DSGN-B.
- Its tasks are the tasks of the feature's implementation plan that are not done, one task of the team's task list for each, named with the plan's id (`impl-k` for IMPL-K). It does not cut a task of the plan into several and adds none of its own. When it thinks the plan needs either, it says so and asks the owner; the plan is changed first, and the task list follows the plan (PRD-Y, ARD-Q). Without a plan it says what is missing, proposes tasks with short names of their own, and waits for the owner's go (ARD-AY). A task whose title does not begin with such an id is refused when it is created, by the hook of DSGN-H (PRD-AE). The lead passes the hook's message on to the owner and does not rename the task to get it through. A step a teammate notes for itself begins with its task's id (`impl-k: write the tests`), and a step of the lead's own begins with `lead:`.
- Each task names the files it may change. Two tasks that change the same file are ordered, and the later one waits.
- One task gets one new teammate, named after the task, and the lead sets the task's status in the plan to `in progress` when it hands the task out, so that "the session that did IMPL-K" can be found later. No more teammates run at once than there are tasks that can be worked on now, and the three to five that the official page advises are the upper limit unless the owner says otherwise.
- A teammate commits only its own files, adding each by path.
- The lead does not do a teammate's task itself while that teammate works. Work from a watched source it never does itself (DSGN-P).
- A teammate's "done" is a claim. The lead runs the task's check itself. When the check fails, the task is not done and the same teammate goes on with it. When it passes, the lead has the teammate write its handoff (DSGN-M), shuts that teammate down by name, sets the task's status in the plan, and marks the task's ticket on the tracker as done. A teammate is never given a second task (PRD-Z).
- Shutting down is a request that a teammate may refuse or be slow to follow (<https://code.claude.com/docs/en/agent-teams.md>). The lead asks once more. If the teammate is still running after that, the lead names it and its pane to the owner, and does not close the pane by itself.
- When a task has no ticket, or the tracker cannot be reached, the lead says so in its handoff and goes on: the status line in the plan is the record.
- When every task is finished the lead runs the full tests and checks. Work that fails is the same task again, not a new one, so the owner is not asked: the lead sets the task's status in the plan back to `in progress`, and the task goes to a new teammate named after it with a number, `impl-k-2`, together with the failure and the id of the session that did the task before.
- Questions that do not block are collected in one list and asked at the end. A blocking question is asked at once.
- Before the lead exits, it shuts down the remaining teammates, each after its handoff, and writes a handoff of its own.

Teammates take their work from the team's task list, not from the tracker. The tracker's tickets are made from the same plan, one per task, and the lead alone marks them, so the two lists cannot drift apart (QUES-D, ARD-Q).

### DSGN-J — Telling a new session about its peers

The hook that already runs when a session starts gives its session id to `ww feature facts --session`, and the facts gain one part: the other sessions that run now in the same checkout, each with its name, its team and what it was last asked. When there are none, it adds nothing. The hook asks for the facts only in a checkout that is in the project catalog and has an active feature, so a session elsewhere is not told. This covers PRD-M.

A session that came first would never learn of one that came later, so it is told again (PRD-AC). The hook that runs when the owner types a message to a session compares the sessions that run now in the checkout with the set this session was last told, which is kept in a small file per session under `~/.ww/`. When the two differ it adds the same lines as at the start, with who came and who left, and stores the new set. When they are the same it adds nothing, so an unchanged checkout costs no tokens. The lines are information: nothing makes the session ask before it changes a file (ARD-X). With the setting `hooks.peers: false` a session is told of nobody, neither at its start nor at a message. If only the start were left out, its first message would bring the whole list.

This runs before every message, so it must be quick. It reads the files in which Claude Code keeps its running processes, `~/.claude/sessions/*.json`, and the state records; it starts no `claude agents` and does not ask the terminal for the names of its tabs. `ps` runs only when a teammate may be running that the files do not name. When the files are missing, `claude agents` is asked as before. Before 2026-12-27 it ran all three programs. On a Mac they took about 2.7 seconds, the hook stops after 2, and so the lines never arrived (`new-issues-2026-12-27.md`, ww-n02).

A session's own team is left out only of this later comparison, for a lead and for a teammate alike, because Claude Code tells a team itself who came and who left. At its start a session is still told of everyone who shares its files, including its team, and when somebody else comes or goes, the list that follows names everyone who is running.

### DSGN-K — After a lead ends

A lead that exits normally stops its teammates first; Claude Code asks before it does (test run 1). A lead that crashes leaves its teammates running, and a resumed lead cannot reach them (test run 1). In both cases the roster still names every member. The skill gives a new lead these steps (ARD-W):

1. It reads the old team from `ww lead brief --json`: the members, their sessions, which of them still run, and for each one that runs the id of its pane. tmux gives every pane an id such as `%12` that stays the same while the pane lives; the pane's place in its window is a number that shifts when another pane closes, so the id is what the lead uses. The records can lag: a teammate is missing from the roster until its first reply is imported, and a session shows as ended after 48 idle hours (DSGN-B). So the lead also names to the owner every pane of its tmux window and of the teammates' session (`<project>-<folder>-swarm`, DSGN-H) that it cannot match to a session.
2. A member that still runs was cut off without a handoff. The lead cannot reach it as a teammate: Claude Code refuses that (test run 1). It runs `ww lead tell <session> "<text>"`, which types one line into that session's pane and presses Enter, asking the member to write its handoff (DSGN-M) and then stop working. The command addresses the pane by its id and sends only when the pane shows an empty prompt line. When the pane shows a question or a permission prompt it sends nothing and says so, because Enter would choose the highlighted answer and a digit would choose a numbered one (key test). A line sent to an empty prompt is taken as the user's message (key test). A session whose last reply ended with a question in plain words has an empty prompt line too: the command sends there, and its output names that question and says that it stays the owner's to answer. The lead's line never answers it. A session is named by its id, or by its name when it belongs to the checkout the command is run in and the name is the only one there.
3. When the handoff is in the diary, or the member does not answer, the pane is to be closed. Closing a pane cannot be undone, so the lead names the panes by id to the owner and closes one only after the owner said so.
4. For each task that is not done the lead starts a new teammate, named as a second teammate of that task (`impl-k-2`), and tells it the id of the session that worked on the task before and that task's handoff.

The owner may instead reopen an old teammate with DSGN-F. It then continues as a session on its own, outside any team: it has no task list, and the lead reaches it only with a message between sessions, by its name. This covers the second half of PRD-N. These steps were tried with real sessions on 2026-12-26 (QUES-K, TST-AJ).

**How a teammate in a pane is found.** Claude Code's list of running sessions leaves out teammates that run in panes of their own, so the Live page took them for ended and had no pane for them. They are found by their command line (`--agent-id <name>@<team>`) and by the transcript that was begun under that name and team since the process started. The roster would not do for this, because it has a teammate only after an import. When two sessions or two processes match, or `ps` gives nothing, the session gets no pane and is not taken for ended. A pane counts as a session's only when the session's process holds the pane's terminal. The line above the prompt of a teammate or a named session carries that name, and is still read as the top of the prompt line; the border of a permission prompt may carry none. A session with a name also draws a line with that name below its dialogs. When it is the very last line of the screen, right below the dialog's footer, it is not part of the dialog (5488b7b5). A session is not told at a message that members of its own team came or left, whichever side of the team it is on, because Claude Code tells a team that itself (DSGN-J).

### DSGN-L — What the Live page needs

The behavior of the page belongs to the analytics-dashboard design; this clause states what this feature adds to it. Each session's data gains its team, its name in the team, whether it leads (it has a teammate, or used a skill for leads: claude-status-bar DSGN-A), and the task it has taken: the task of the team's task list that names the teammate as owner and is in progress, read from Claude Code's task files in `~/.claude/tasks/<team>/`. The page groups cards by project and then by checkout, keeps a team's cards together with the lead first, and shows for each feature which of its documents exist and which are final, read from the `state` line at the top of each document. This covers PRD-O, PRD-P and PRD-Q. One small addition comes from the comparison with other tools (`../raw/research/2026-12-25-ade-ui-comparison.md`): the browser tab's title starts with the number of sessions that wait. As built, each session's data also names its checkout (the top folder of its repository) and the state of each document of its feature, and a lead's mark counts the teammates that run now. Cards keep the order analytics-dashboard ARD-CT gave them, A to Z by name, so that a card does not move when its state changes; a team stands as one block, its lead first, where the first of its cards would stand. Putting waiting sessions first was built and taken out again, because it overturns that decision. A folder of checkouts is not a checkout: a session whose folder is such a folder, by its project's path in the catalog, is shown under that project, before the checkouts, with no mark.

These three requirements stay in this feature's PRD, and everything else about the page stays in the analytics-dashboard documents (QUES-F, ARD-Y). That includes answering a waiting session from the page, which exists already (analytics-dashboard design, DSGN-DE to DSGN-DL) and which this feature reuses in DSGN-N. Reopening an ended session with one click, starting a session from the page, and the other additions of the comparison are left for later (ARD-T).

### DSGN-M — The handoff diary

A handoff is written in two places with the same text (PRD-T, ARD-O). The tracker's copy exists already: a comment that starts with `## Handoff` on the feature's main issue. Today a session writes that comment itself, as the skill `spec-ticket` of the-super-lab tells it, and `ww handoff` reads it and writes one for a session that closed without one (`src/ww/handoff.py`). When the tracker is a local file, that file plays the tracker's part in everything below. The second place is new: the handoff diary, the file `docs/state/handoff.md` in the feature's checkout. The folder `docs/state/` is not committed; where a repository does not ignore it, the command adds the diary to that repository's local `.git/info/exclude` and says so. So the diary stays on this machine, and it is separate from `todo.md`, which lists unfinished work and is edited in place.

**What an entry is.** The diary is only added to, by the command and never by hand. Each entry is the handoff as it stands on the tracker: its `## Handoff` line with the date, the branch and the checkout, its lines, and the line that names the session, `<!-- session:<id> -->`. The command adds one more line with the time of writing and the feature's name, and the same line goes into the tracker's copy, so that one handoff carries one time in both places. A teammate's handoff is about one task and says so: its `## Handoff` line carries the plan's id, such as `IMPL-K`. A handoff without an id is about the feature.

**Writing.** `ww handoff write` takes the text and puts it in both places. It adds to the diary under a file lock, because several teammates may write at the same moment. Before it sends to the tracker it removes secrets and refuses a tracker that is not private, as already happens with the handoff that walter-worker writes itself; that one goes to both places too. When the tracker cannot be reached, the entry goes to the diary alone and the command says so; the next write sends the diary's entries that never reached a tracker. An entry that was on the tracker once is not sent again by itself, even when it is missing there now or the feature's main issue has changed: somebody may have deleted it because it held something private. A small file on this machine, `~/.ww/handoff/<feature>.sent.jsonl`, notes which entries wait and which were sent. The line the session-start hook gives every session about handoffs, and the skill `worktree-lead`, tell a session to write with this command.

**Reading (PRD-U).** `ww handoff show`, which the session-start hook already calls, and the brief of DSGN-B read both places as one list. An entry found in both, by its session line and its time, counts once. Of the handoffs about the feature, the newest is shown, wherever it came from, and when the two places differ one line names the date of the other's newest. The handoffs about single tasks written after it are listed below it, one line each; a teammate is given in full only the handoff of its own task. When one place is empty or out of reach, the other is used and the line says which was missing. Two rules are older than the diary and still hold: the handoff of the current branch is preferred to a newer one of another branch, which is only named, and the copy of the tracker's handoffs saved at the last reading is used when the tracker is out of reach and the diary is empty.

**Filling the diary on reading.** A session that follows `spec-ticket` writes straight to the tracker and not to the diary, and that skill belongs to another project which this feature does not change. So reading the handoffs also adds to the diary every handoff of the tracker that the diary lacks. Nothing is sent to the tracker when they are read. The tracker's copy is the one that survives when a checkout is deleted; the diary is the one that survives when the tracker is out of reach (ARD-AB).

No program watches for a merged pull request: writing a handoff after a merge is a rule of the skills, like writing one before stopping.

A decision does not belong in a handoff. A decision, including a priority among features, goes into the decision history, and the plan changes from there (ARD-O).

This clause covers PRD-AF.

When git already tracks the diary, the command warns the writer and names `git rm --cached`.

### DSGN-N — The terminal window

`ww lead inbox` is a small terminal program for the questions sessions wait on. It covers PRD-V, PRD-W, PRD-AD and PRD-X, and it is the terminal layer that the mock `../raw/mockups/2026-12-25-terminal-live-mock.txt` drew.

**Where it runs.** In a tmux pop-up, a window that tmux draws over the current pane and removes when the program ends: `tmux display-popup -E "ww lead inbox --folder <the current pane's folder>"`. A pop-up does not know which pane it was opened from, and a command in the status bar runs in no pane at all, so both printed lines pass the current pane's folder with `--folder`; without it the command uses its own working folder. For the same reason the key also passes the name of the terminal it was pressed in, with `--client`, and Enter switches that terminal; without it the terminal used last is taken. tmux 3.4 has pop-ups, and the owner already opens one with a key (`~/.tmux.conf`, line 14). A pop-up can hold a program with keys and a mouse, and a program inside it can switch the terminal to another pane (`../raw/research/2026-12-25-terminal-window-and-send-keys.md`, part 2).

**What it shows.** The sessions whose state in the Live records is `waiting`, for the project of that folder; `--all` shows every project, and so does a folder that belongs to no catalog project. There is one tab per waiting session, with the session's name, its checkout and how long it has waited. The tab's body is what the page's code reads from that session's pane (`answers.read` in `src/ww/dashboard/answers.py`): the question and its answers with their keys, or for a permission prompt the tool, what it is for, and the command it asks to run (below). The list is read again while the window is open; a tab keeps its place, a session that starts to wait is added at the end, and one that no longer waits is marked and not removed, so that a key never lands on another session's tab. Reading a pane uses no model, so the window costs no tokens. When the sessions cannot be read, for example because the database is damaged, the window says so with the reason, also when it has shown nothing yet. It tries again every two seconds, and the message goes with the first reading that works.

**Keys.**

| Key | What it does |
|---|---|
| Left, Right, or Tab | Go to another session's tab |
| Up, Down, Page Up, Page Down | Scroll what the tab shows. A line says how many rows are above and below |
| The key of an answer, a digit or a letter | Choose that answer of the question or the prompt |
| `i`, then text, then Enter | Send the text as the answer, where the question takes text. While the line is open every key is text, and Escape leaves the line |
| Enter, with no line open | Go to the session's pane and close the window |
| `q` or Escape, with no line open | Close the window |

An answer that allows something from now on, such as "yes, and do not ask again", is sent only after the same key is pressed a second time. The second press is needed for every answer to a permission prompt other than a plain "Yes" and one that begins with "No", so an answer with unknown wording falls on the safe side.

**Against a key that was not meant.** No answer except "No" is taken before every row of the question and its answers has been on the screen; this holds for a choice too. A question that changed on the screen takes no answer key for 1.5 seconds, as on the page, and a tab that was just opened takes none for half a second. A character that arrives within 0.7 seconds of the one before is not taken as an answer, so a key held down cannot confirm. Several characters that arrive in one piece while no line is open are taken as pasted text and refused, unless the first is `i`. Text begun for one question is not sent to the next. Control and invisible characters in a command are written out, as `<U+001B>`. A row that continues a long line of a command is marked `↪`.

**Sending.** The window sends through the same entry the page's answer request uses, the function `answer` in `src/ww/dashboard/live.py`, and never calls the key-pressing function `answers.send` by itself, because the check is in the entry and not in the sender. So the checks are the page's (analytics-dashboard design, DSGN-DH): the session is looked up again and its pane read again, the answer is refused when the mark of the question on the pane is no longer the mark of the question shown, a number is sent as that key, text goes through tmux's paste buffer, and the keys go to that one pane by its id. The key test showed why the check is needed: a number chooses at once, without Enter, and a number sent to a session that shows no question lands in its prompt line as text. The window adds two checks of its own before it calls the entry, because tmux would otherwise send the key somewhere else: it sends nothing when the pane is in tmux's copy mode, where a key scrolls instead of reaching the program, and nothing when the pane's window has `synchronize-panes` on, where a key goes to every pane of the window. After sending, the tab shows what the pane shows next, and says "not taken" when the pane still shows the same question. The entry reads the pane once more and compares the mark as the last thing before the key, because it looks at all other sessions between its first reading and the key (26 to 106 ms, measured with 5 panes); this narrows the gap but cannot close it. Two prompts in a row with the same command cannot be told apart, so the tab then says "Not taken, or asked again".

**What it cannot do.** A session that does not run in tmux has no pane to read or type into; its tab says that it is answered in its own terminal.

**Permission prompts (PRD-AD, ARD-AC).** A permission prompt is the one thing the owner approves that cannot be taken back, so it is shown in full before it can be answered. Claude Code draws the command, or the change to a file, in a box inside the prompt. Before IMPL-S the page's code left that box out, because a command can hold a secret, and showed only the tool and the purpose line, which Claude writes itself. It also made the mark from those words alone, so two prompts in a row for the same tool with the same purpose line had the same mark, and the check before a key could not tell them apart. In a team that is likely: a teammate's permission prompts appear in the lead's session one after the other (<https://code.claude.com/docs/en/agent-teams.md>).

The code that reads the prompt is therefore changed first, for the page and the window alike (analytics-dashboard design, DSGN-DF, changed by that feature's ARD-DM):

- The text of the box is read with the prompt, and the mark is made from it too. A second prompt with another command has another mark, and an answer meant for the first is refused. Two prompts with the very same command still have one mark; an answer then allows that same command, for whichever session asked.
- The window shows the command above the answers. The page shows it only to a browser on the machine the sessions run on; another machine sees the tool and the purpose line as before, and gets no mark for a permission prompt, since a mark made from a command would let it test a guess. The command is read from the pane each time and is kept nowhere.
- The reader offers an answer only when it is sure where the prompt begins and that it read the whole box. A box can hold text that a session wrote, or a file's own text, and that text can hold lines that look like the borders Claude Code draws and so draw a harmless-looking second prompt. The reader before IMPL-S was fooled by a real screen of this kind: a file with one very long line, whose wrapped rows have neither a line number nor a bar in front, was reported as a Bash command that lists files (`tests/python/fixtures/live_answers/perm_edit_forged.txt`). So the reader also reads the pane's lines above the visible screen. The prompt's top is the nearest rule above the question that starts at column 0 and is as wide as the pane, as every real border in the captured screens is; an indented line is never taken as the top. The default is "answer it in the pane": the reader flags the prompt as not safe to answer whenever it cannot tell where the prompt or its box begins, or meets a drawing it does not know, and in any case in these three:
  1. A border-like line stands inside the box, at any indentation and of any width, including behind the bar `│` that Claude Code puts before the lines of a longer command; or a border-like line stands above the top, at column 0 and as wide as the pane. **Answered for the owner:** above the top only such a line counts, because earlier text in a session often holds indented or shorter ones, and the wide rule would flag harmless prompts. `perm_edit_forged.txt` comes out flagged, never as a Bash command.
  2. The top of the prompt or of its box is not in what was read, because the prompt is taller than that. In Claude Code's default screen mode the pane's earlier lines still hold the top. In fullscreen mode (`"tui": "fullscreen"`, which the owner's settings have) the pane has no earlier lines, so there every prompt taller than the pane is answered in the pane.
  3. A permission prompt shows no box the reader knows, as is the case with the one that starts a workflow.

  A dialog with a box is a permission prompt whatever its question and footer say: the prompts to fetch a page and to approve a plan have a box, and the reader before IMPL-S took them for a choice and left the box out. A flagged prompt is shown with that remark and without a way to answer: Enter jumps to the pane, and it is answered there. A permission prompt that comes without its command is never answered from the window or the page.
- On the page, when the prompt under an open box changes to another permission prompt, the new buttons take no click for a moment and the box says that this is a new prompt, so that a click meant for the first does not land on the second. The window has this already: its tab says that the question changed.

How Claude Code 2.1.349 draws these prompts was captured from real sessions (QUES-O; the screens `perm_*.txt` under `tests/python/fixtures/live_answers/`). A command is not shortened in its prompt, up to the 200 lines that were tried, and each row of a command that takes more than one row begins with `│`. When the prompt is taller than the pane, a line `↑ N more lines` stands above its footer. No permission prompt was answered in that trial or in the key test; the field case TST-AK tests that in the window.

**The count.** `ww lead inbox --count` prints the number of sessions in the state `waiting` for the project and ends; it is made for tmux's status bar, which runs a command and shows its output. `ww lead inbox --tmux` prints the two lines for the owner's tmux configuration, one for the key that opens the window and one for the count. The command installs neither.

### DSGN-O — The trace

A task can be followed through four records, each of which exists for another reason (PRD-AB, ARD-R).

| Step | Record | Who writes it |
|---|---|---|
| Requirement to task | Each clause of this design names the requirements it covers, and each task of the implementation plan names the clauses it builds | The plan's author |
| Task to teammate | The team's task list carries the plan's id, and the teammate's name is that id; the roster keeps the name with the session (DSGN-G) | The lead, by the rules of DSGN-I |
| Task to ticket | The tracker has one ticket per task of the plan; the lead marks it done when the task is accepted, and sets the task's status in the plan with the date and the commit or pull request | The lead |
| Task to session | The handoff carries the plan's id and ends with the line that names the session, and the diary and the tracker keep it (DSGN-M) | The teammate, then the lead |

Nothing new is stored for the trace. `ww lead reopen impl-k` finds the session by the teammate's name (DSGN-F). Every feature has a task K, so the name alone is not enough: the command takes the sessions of the checkout it is run in first, and lists the ones of other checkouts below.

### DSGN-P — Watching a source

The owner names a source in a prompt to a running lead. The skill `lead-watch` then says what the lead does, what its teammates do and when the owner is asked. This covers PRD-AG, PRD-AH, PRD-AI, PRD-BA and PRD-BB.

| Source | How the lead learns of new work | How it handles it |
|---|---|---|
| Issues of a GitHub repository | `ww lead watch <owner/name>` under the Monitor tool | Cause, failing test, fix, one pull request per issue, unless the owner's skill or prompt says otherwise |
| Slack or another source | A recurring job that reads the source's MCP tools | The skill the owner names, `research` when none is named; the answer goes into the thread |

**The command.** `ww lead watch` asks GitHub every 60 seconds for the open issues, through `gh`, and prints one line for each that waits. `--label`, given more than once, keeps only issues with all the labels; capitals do not matter, as on GitHub. An issue waits as `new` when no claim holds on it, by the rule of DSGN-Q, and this lead has not written on it, or gave it back. When it still has the label `claimed`, the line adds `labelled claimed but no claim holds`, because somebody may still work on it. It waits as `answer` when a person commented after the lead's last comment; a comment of an account that GitHub calls a bot, such as a coverage report, is no answer. The line says whether the owner wrote it, the owner being the account that `gh` is signed in with. The first line is the mode of `/pr-mode` for this session, and another follows when the mode changes; the hook of that mode is still what holds a call back. The lead and the owner write with one GitHub account, so the lead ends its comments with `<!-- ww-lead:<folder> -->`, `<folder>` being the checkout's folder; comments that sessions write, such as claims and handoffs, are not taken for a person's. A session's comment is known by its hidden mark or by its first word (`claimed-by:`, `released:`, `handed-off:`, `done:`). Both count only in a comment of the owner's account. Anybody can copy them, so what another account writes is taken for a person's, also the claim of a colleague. While it runs, a line is printed once; at the next start, whatever still waits is printed again. When GitHub cannot be read it says so once and goes on trying. It writes nothing, on GitHub or on disk. It sees the last 50 comments of an issue, or all of one labelled `claimed`, and not that one of them was edited.

**Replies elsewhere.** A second question to GitHub brings the 30 closed issues and the 10 merged pull requests that changed last; a new reply moves its own to the top. That is the one limit. A third brings every pull request that is not merged, open or closed, 20 to a page, so a reply on one is seen however many others changed since (ARD-BD). Of each pull request it reads the newest 50 comments, 30 reviews and 30 line threads with the newest 10 remarks of each, and all of a list that has more, 100 to a page: comments the watch leaves out, such as a bot's, could push out one that waits. So it does with the comments of an issue. A review counts from when it was sent, a line remark from when it was published; a draft is not shown. A mark counts only as the whole last line of a comment, where its writer puts it; a quoted one, `> <!-- … -->`, or one behind text, is none. All 129 marked comments of both repositories had it so on 2027-01-02. Any reviewer's `ww-review:` mark is a review, also that of the owner's review lead, `<!-- ww-review:walter-worker-github-pr-review -->`. With at most 50 open issues, 20 pull requests that are not merged and 30 threads on each, a reading is three requests and costs 12 points of GitHub's 5,000 an hour: about 720 an hour at one reading a minute. Each further 20 such pull requests add a request of 7 points (asked with `rateLimit(dryRun:true)` of cicidi/walter-worker and cicidi/the-super-lab, 2027-01-02; walter-worker then had 17 open and 3 closed ones not merged). They never wait as `new`, and `--label` does not matter for them. A closed issue waits when a person commented after the lead's last comment. A pull request waits when the lead signed its text or a comment there, and a person then wrote a comment, a review with words, or a remark on a line. A review that requests changes counts also without words, as GitHub gives its state. A bot's review or line remark counts too; a bot's plain comment still does not. The line then says `pull request #12` or `closed #7`. It names the latest review since the lead's last answer, also behind a later comment, as `review on pull request #12 by bob`; else the last entry. Its key stays the newest entry's, so anything new shows again. A comment of the owner's account with the review agent's mark, `<!-- ww-review:<folder> -->`, waits as `review on pull request #12 by the review agent`. A review or line remark of the owner's account without a mark waits as `review on pull request #12 from the owner's account`, apart from a plain comment: the owner's own reviewing agent writes so, and it cannot be told from the owner. The skill has the lead check its points and argue where they are wrong; it is no order of the owner and never a yes to what the lead asked (ARD-BD).

**Who does the work (ARD-AW).** The lead claims the piece, makes its checkout and hands it to one new teammate, also when it is small or the only one. At most three run at once. A teammate starts in the lead's folder, so its brief names the absolute path of the piece's own checkout. The checks, and the clean copy of DSGN-I, are made there.

- The teammate finds the cause, writes the failing test and the fix, runs the full tests and commits. Its report has at most ten lines.
- The lead runs the checks again and looks at their last lines. What they find goes back to the same teammate.
- What the pull request needs later goes to whoever "Who fixes" below names.
- A bug of the lead's own feature that is not merged yet is handed out too. That teammate works in the lead's checkout and on its branch, and the fix goes out with the feature's pull request.
- The lead alone pushes, opens and merges the pull request, and writes at the source; apart from it only the review agent posts there, its verdict.
- Where agent teams are off, an ordinary background subagent does the teammate's part, and its report takes the place of the handoff.

**The review (ARD-BD).** Every pull request is reviewed by another agent before it is merged, in both PR modes. When the owner has an agent that reviews the repository's pull requests, its review is the one needed, and the lead starts no second reviewer. The lead knows of it when the owner says so, or when earlier pull requests of the repository carry such reviews. Such a reviewer may merge by itself; the lead then does not merge, a pull request found merged counts as merged, and the lead goes on with the clean-up. When it does not merge, the lead asks the owner. Only where there is no such reviewer does the lead start a fresh agent, `review-<number>`, that is neither the teammate nor the lead. It reads the issue, the diff and the check results and posts one comment on the pull request. Its first line is `review: approve <sha>` or `review: changes <sha>`, with the head commit it reviewed. Numbered points follow, and the mark `<!-- ww-review:<folder> -->` ends it. It is a comment and not a review of GitHub's, because GitHub does not let an account approve its own pull request, and the agent writes with the owner's account. The lead answers point by point, `fixed in <sha>` or `disagree:` with evidence (a file and line, test output, a spec id, a link to a doc); it never disagrees without evidence. It resolves a line thread only when its point is fixed or withdrawn. After each push the reviewer gives a new verdict on the new head. After each answer to all points the lead sets the label `ready to review` again. A point that still stands after three rounds goes to the owner, and the owner's word counts (ARD-BI). A change request from a person or a bot is handled the same way.

**The review lead (ARD-BI).** This covers PRD-BW. The owner can name a session the review lead of a repository; it is then the owner's reviewing agent of the paragraph above. It reads the list of open pull requests every 60 seconds with one `gh` command under the Monitor tool, which prints a line when one is new or changed, by a push, a label or a comment. For each that waits it starts a new reviewer, `claude -p` or `codex exec`, in the checkout of the pull request's branch, or in a detached one that it makes. It puts the issue, the discussion, the check results and the diff into files for it. The reviewer reads them with the spec and the project's rules, and answers in text. It has no tool that writes, no hooks and no way to GitHub: the review lead checks the first line of the answer and posts it.

- **Labels.** One state label at a time: `ready to review`, `review complete`, `need human in the loop`. Another, `<provider>/<model>`, names the model that wrote the pull request. A pull request without a state label is treated as ready, because other agents do not know the labels. A label carries no verdict; the verdict names a commit and stands in the comment.
- **Model and effort.** The reviewer is of another provider than the author. The size of the change, small, normal or complex, decides the model and the effort; the skill holds the table. When that provider cannot be asked, the pull request waits and the owner is told.
- **Rounds.** Points are numbered and keep their number. A round is one `disagree` and the review that answers it, counted for each point from the comments, so a restart loses nothing.
- **Another account's pull request** is reviewed only after the owner said yes, as an issue is.
- **Merge.** The review lead merges what is approved, with the command and the PR mode of "The merge" below. Then it deletes the branch, here and on GitHub, and the checkout, with one command. That command deletes nothing when the pull request is not merged, the checkout holds something that is not in it, a program has its working folder there, or another open pull request has the branch as its base. The branch on GitHub goes only while it stands on the merged head. Files that git ignores, apart from caches, are copied out first, each time to a new folder. When `lsof` fails, nothing is deleted. The checkout of another lead's teammate is left to that lead, because a teammate works there by absolute path, which no test sees.
- **After an approval.** The author pushes nothing more unless there is a conflict or a failed check. A moved head needs new checks and a new review. When a check shows a defect, the approval is taken back by a new verdict. Pull requests that rewrite the same generated files get an order and are merged one at a time.
- **Up to date.** After a merge the main checkout is pulled, by fast-forward only, and the plugins on this machine that come from the repository are updated. A new checkout always starts from the default branch as GitHub has it, after a fetch.

```mermaid
flowchart TD
  A[Pull request opened, or out of draft] --> R[ready to review]
  R --> N[New reviewer: other provider, model and effort by size, in the checkout]
  N --> H{Head moved meanwhile?}
  H -- yes --> R
  H -- no --> C[Review posted: review complete]
  C --> V{Verdict}
  V -- approve --> M{Checks pass, no conflict, PR mode allows}
  M -- yes --> E[Merged] --> K{Nothing unsaved, no session in the checkout, no pull request on the branch?}
  K -- yes --> D[Branch and checkout deleted]
  K -- no --> W[Left alone, tried again later]
  M -- no --> F
  V -- changes --> T{A point stands after its third round?}
  T -- yes --> P[need human in the loop]
  P -- the owner decides --> R
  T -- no --> F[The author fixes, or disagrees with evidence]
  F --> R
```

**Who fixes (ARD-BD).** A change asked for on a pull request that is not merged, a failed check and a merge conflict go to the issue's teammate again. The lead looks at the checkout first. When it is gone, the lead makes it again from the branch on origin, with `git worktree add`, at the usual path, activates the feature there, and tells whoever gets the work that the checkout was made anew; a teammate's session resumes anyway, because it was started in the lead's folder, so the checkout has to be checked before. Then: when the teammate still runs, the lead sends it a message. When it has ended, the lead resumes that very session with `ww lead reopen <id> --run` (DSGN-F), by its whole id from its handoff or `ww lead brief --json`. Either message names the absolute path of the checkout. When the session cannot be resumed (`ww task worker` says so, or `--run` says "was not started"), a new teammate, `issue-170-2`, works in the same checkout, briefed with the issue, the pull request, every review point, the old session's id, its handoff and the feature's spec documents. A resumed session that gives no answer has not ended: tmux only says that a window was made, so the lead looks whether the session is in the list of sessions and what its window shows, and names the window to the owner, who decides. It starts no new teammate, as two sessions would change the same files.

**The merge.** The skill holds one command for it, and TST-AV runs that command. It asks GitHub for the head commit of the pull request and goes on only when the checkout stands on that commit and has no other change. It then reads the pull request's comments and goes on only when the last verdict is `review: approve` and the head commit (TST-FC). A verdict is a comment of the owner's account whose first line is one and whose last line is the whole mark `<!-- ww-review:<reviewer> -->`, `<reviewer>` being the checkout of whoever reviews, by default the lead's own; one that quotes the mark, or of another reviewer, is none. It also stops when a reviewer's last opinion on GitHub asks for changes: for each person the last review, by the time it was sent, that approves, asks for changes or was dismissed. A plain comment does not lift a change request, and a deleted account's review counts on its own. It does not use GitHub's `reviewDecision`, which is empty without branch protection, nor `latestReviews`, which was empty on every pull request of cicidi/walter-worker and cicidi/the-super-lab on 2027-01-02. Both are read in one call, and again after the checks, right before the merge, because a change request can come while they run. The lead merges only pull requests whose reviewer it started itself, so the gate holds for whatever it merges. Then it runs the project's checks into a log file, asks for the checks on GitHub, and merges with `--match-head-commit`, so a commit pushed meanwhile is not merged. Whatever fails, it says `not merged` and ends with an error. The end of the log is read separately, because a pipe into `tail` hides a failed check. A project without checks on GitHub leaves `gh pr checks` out.

**The task check.** The hook of DSGN-H also lets through a title that begins with `issue-` and a number. It cannot tell whether the lead was told to watch anything; like `lead:`, it checks the label only.

**The five minutes.** The lead asks in plain text and runs `sleep 300` in the background. The end of that command wakes the session. A question asked with the tool `AskUserQuestion` would hold the session until it is answered.

A lead watches only while its session is open. Two leads that watch one repository are kept apart by the claim on each issue.

**A claim older than 24 hours.** The lead whose mark is on it is not offered the issue again. Another lead is, and looks first whether the work still moves. If so, it says in a signed comment that it leaves the issue alone. It is then not offered the issue for 24 hours, or until somebody gives the issue back. A lead whose work takes longer than 24 hours claims again.

**Who speaks (PRD-BX, ARD-BJ).** Every comment and the text of a pull request carry the identity line of DSGN-Q, which `ww task whoami` prints: `Issue lead` for the lead, `PR reviewer` for the review agent. It is the first line, or the second in a claim, a give-back and a verdict, so `ww lead watch` and the merge command read them as before. A remark on a line of code has the short form `PR reviewer · codex 22cd7e58`. Who wrote the code never signs as its reviewer. All of it is in English; a quote keeps its language.

The command cannot speak for a reviewer started with a command of the skill: Claude Code has no shell there, and Codex keeps no file of its session. So whoever started it, a review lead or the lead of the issue, posts the review and writes that line below the verdict, with the reviewer's session and model and not its own.

Claude Code is given the session's id (`--session-id`); Codex prints its own at the start. Such an id says who judged and opens nothing. The line `reviewed by: <model>, <level>` stays at the end.

What the review lead writes itself has its own line, as `PR reviewer`. A verdict that takes an approval back ends with the mark `ww-review` too, or the merge command would not see it.

**The last worker first (PRD-BY, ARD-BJ).** Before the lead gives out an issue, also one whose claim ran out or was given back, it runs `ww task worker <number>` (DSGN-Q) and does what that says: a message to a session that runs, `ww lead reopen --run` for one that has ended, and a new teammate only when the command says that a new session takes the issue, or `--run` says "was not started". When the last worker is the lead itself, its own teammate gets the issue. As soon as a worker runs it prints its own identity line and reports it to the lead, because a teammate writes nothing on GitHub. The lead puts that line into a comment of its own. When the worker changes, the comment has a second line, `replaces: <old id>, <why>`. The teammate of "Who fixes" is this last worker, also when a review lead found the point.

### DSGN-Q — Tasks for more than one kind of agent

`ww task` reads and writes the issues of the tracker through `gh`. This covers PRD-AJ, PRD-AK, PRD-BX and PRD-BY. Without `--repo` the repository is the checkout's tracker, and the tasks are the issues with the label of its feature.

| Command | What it does |
|---|---|
| `ww task list` | Each open issue as free, blocked by another one, or claimed and by whom |
| `ww task claim <number>` | Takes a free task, prints it, and adds its line to `docs/state/todo.md` |
| `ww task done <number>` | Closes it with the commit and ticks its line. A title such as `[cart] IMPL-B — …` names a step of a plan, which must be marked done first |
| `ww task release <number>` | Gives it back, with `--note` for the next one |
| `ww task run <number> --with codex` | Claims it for the other agent, starts that one and writes its report into the issue |
| `ww task worker <number>` | Names the last worker of an issue and says what to do: send it a message, open it again, or start a new one. Reads only |
| `ww task whoami` | Prints the identity line of the session it runs in; `--as` names the role `lead`, `worker` or `reviewer`. Reads only |

**The claim.** It is the comment `claimed-by: <branch> @ <folder> <time> (<agent> <session>)` with the label `claimed`. The agent is read from the names that Codex and Claude Code give their commands: `CODEX_THREAD_ID` and `CLAUDECODE`. A claim holds for 24 hours, until `handed-off:` or its own `released:` follows. It counts when the user's own account wrote it, or one that GitHub calls `OWNER`, `MEMBER` or `COLLABORATOR` of the repository (the field `authorAssociation`). On a public repository anybody can write these words, and a `CONTRIBUTOR` is anybody who once had a commit merged. An account gives back only its own claims. An edit does not renew a claim: the 24 hours begin when the comment was first written. The label without such a comment is no claim. When the label is on, all comments are read, so that nobody can push a claim out of view by writing many. `ww lead watch` uses the same rule. After claiming, the command reads the comments again; when another claim was first, it takes its own back. Any session of the checkout can finish or give back a task of that checkout, so a lead can close what Codex did.

**The identity line (ARD-BJ).** Each comment of `ww task` says for whom it speaks, in the form `<role> · <agent> · session <full id> · model <model id>`. It is the second line after `claimed-by:`, `released:`, `handed-off:` and `done:`, and the first line elsewhere. The roles are `Issue lead`, `Issue worker` and `PR reviewer`. Without `--as`, a session that loaded a lead's skill is the lead and any other is a worker. A person gets no line. What is not found is `unknown`, and the claim holds all the same.

- **Claude Code.** A subagent sees the session id of the session that started it. So the transcripts of both are read: the one whose running call is this `ww task` command is the one that writes, and a subagent signs `subagent of <id>`. A call in the background is known by the time it began. The model is that of the newest reply.
- **Codex.** A helper of a session has a thread id of its own. The model is that of the last turn in the session's file.
- **OpenCode.** The id comes from `WW_OPENCODE_SESSION`. Its plugin sets it to the session at the top, also for a command of a subagent. So the sessions below that one are looked at too. The model and the running call are read from OpenCode's database.

**Known limits of the line.** One case is read wrongly: a subagent whose command in the background waits more than 5 seconds before it calls `ww task`, while the lead runs a `ww task` of its own, signs as the lead. Four cases give `unknown` although a session wrote:

- a script of a lead that calls `ww task`, once any subagent of the session has left something in the background;
- a session with subagents, when Claude Code writes the call down over 1.5 seconds after `ww` started, or `ww` starts over 5 seconds after a call in the background (not measured on a busy machine);
- a model whose name has two slashes, because only plain names are published;
- a session of Cursor, until cicidi/walter-worker#341.

**The last worker (PRD-BY).** The last comment with an `Issue worker` line names it. Only comments of accounts whose claims count are read, and a claim that was taken back names nobody. `worker` then asks whether that session runs (DSGN-F), and only after that for its folder and repository.

**The decision (ARD-BJ).** A new session is offered only when nobody works on the issue, or when the last worker is shown to have ended and cannot be opened. The first row that fits counts:

| Case | Answer |
|---|---|
| A claim of another checkout holds, and the caller's session did not make it | **owner**: it cannot be told who works on it |
| No worker is named | **new** session |
| The session of the last worker is `unknown`, also when an earlier one is known | **owner** |
| The caller is a subagent of the session that is, or whose subagent is, the worker | **parent**: that session has the issue, and the caller reports to it |
| The worker is the caller's own session | **you**: go on; a lead gives it to its own teammate |
| The worker is a subagent of the caller's own session | **yours**: the caller knows whether it runs, and waits for it, goes on with it by a message, or gives the issue to a new one when that fails |
| This machine does not know the session, and it does not run here. It can be one of another machine | **owner** |
| It cannot be told whether the session runs | **owner** |
| The worker is a subagent of a session that runs | **owner** |
| The worker is a subagent of a session that has ended | **new** session |
| The session runs in a folder of another project. Clones of one repository share their first commit and are one project | **owner** |
| The session runs, and is one of Claude Code, also when its folder is gone | **message** to its name |
| The session runs, and is one of Codex | **window**: no message reaches it, so the lead tells the owner |
| It has ended, and its folder or its transcript is gone | **new** session, after a try to make the folder again |
| It has ended, and ran in no checkout of this repository | **owner** |
| It has ended, and the folder of its notes cannot be written, so `--run` would open nothing | **new** session |
| It has ended | **open** it again with the printed command. When that says "was not started", a new session takes the issue |

For **owner** the command gives the reason, and the lead passes it on and starts no second session.

Known limit: two projects with the same first commit, such as a fork or two copies of one template, count as one.

**Starting the other agent.** `run` gives `codex exec` or `claude -p` the text of the issue and the owner's own comments on it, never those of anybody else, and refuses an issue that another account wrote. The agent works in the checkout, commits, and pushes nothing. After `--minutes` it is stopped, with every program it started. The report goes into the issue in a code block, without keys and without the path of the home folder, together with the commits that were made. The task stays claimed.

**The worker of a run (ARD-BJ).** The claim is signed by the session that gave the order. A comment names the started session and its model as soon as both are known, at the latest after a minute, and the worker it replaces with the reason given in `--why`. The session of Codex is found by a random mark at the end of its prompt, and Claude Code is given its id. The prompt asks for the report in English.

**Limits.** Only trackers on GitHub are supported; a local or a Jira one is still used as the skill spec-ticket says. Inside the sandbox of Codex a command has no network by default, so a Codex session asks its user before `ww task` reaches GitHub. A Linux that forbids programs to open a sandbox of their own makes every command of `codex exec` fail; the report then says so (seen on Ubuntu, 2026-12-28).

A new session of a feature whose tracker is on GitHub is told of `list`, `claim` and `done`.

### Asking other models

DSGN-R to DSGN-AB are in the part [asking other models](walter-worker-swarm-design-asking-models.md): `ww ask`, `ww team show`, `ww models` and the rule for Codex, for PRD-AL to PRD-AX and PRD-BC.

### The record of asked models

DSGN-AC to DSGN-AH are in the part [the record of asked models](walter-worker-swarm-design-call-record.md), for PRD-BD to PRD-BL.

## Testing Decisions

Three kinds of test are used, and the [test plan](../test-plan/walter-worker-swarm-test-plan.md) says which case uses which.

- **Automated, no Claude.** The brief, the recent-first rule, the roster columns, the page's grouping, the gate, the hook that refuses a task, the handoff's two places and the peers are tested with prepared data: a catalog, a few git repositories made in a temporary folder, and a small database. The terminal window is tested the same way: what it shows is computed from a prepared screen text, and what it sends is checked against a stand-in for tmux, as the page's own tests of `answers.py` do.
- **Field test.** Behavior of Claude Code itself (teammates in panes, messages between folders, the task list, resuming, shutting a teammate down, a real question answered from the window, the steps after a lead ended) is tested by starting real sessions in a tmux server of their own, as the test runs did. It costs tokens and is run by hand before a release of this feature, not on every commit.
- **By hand.** What the owner sees in a real terminal: the pop-up over the owner's own tmux and the count in its status bar.

Each success metric of the PRD is verified by the cases the test plan's Traceability table names for its requirements (QUES-G, ARD-Z).

## Out of Scope

Out of scope is listed in the [PRD](../prd/walter-worker-swarm-prd.md#out-of-scope).

## Further Notes

Instruction files in Claude Code's own temporary folder are not loaded (test run 3), so a field test must use an ordinary folder. Test sessions land in the analytics database like any other; a field test names its sessions with a prefix so that they can be told apart and removed. A field test may not answer a permission prompt or a folder-trust question for the owner by itself: the script stops there and the owner presses the key, as in the key test. The page's code lists the panes of the everyday tmux server only, so a field test of the window has to point it at the test's own server; how to do that is for IMPL-I to settle. The skill `spec-ticket` of the-super-lab still tells a session to write its handoff straight to the tracker; DSGN-M makes that harmless, and changing that skill is work for that project, not for this plan.

## Alternatives Considered

- **A third-party orchestrator** such as those surveyed in `../raw/research/2026-12-16-swarm-landscape-and-value.md`. Rejected by ARD-A: the vendor's own features are replacing them.
- **One team for all features.** Rejected by ARD-G: a teammate cannot work in another folder.
- **Independent named sessions only, no agent teams.** They survive a lead and can be resumed, but have no shared task list and no automatic report. The owner chose agent teams inside a checkout (ARD-F); independent sessions remain the way back in DSGN-K.
- **A registry file that sessions write themselves.** Rejected: Claude Code already writes the team and the name into each transcript, and a file that sessions must remember to write goes stale.
- **A tech lead above the features**, for all projects (ARD-H) or for one (ARD-M). Both were built, and replaced by ARD-AF: the owner wants one lead per feature.
- **Passing every question through a lead's conversation.** Rejected by ARD-P: each one costs a model turn and fills the lead's context.
- **A panel inside Claude Code for the questions.** Claude Code's interface for add-ons can draw a panel beside the chat that takes keys (`../raw/research/2026-12-25-terminal-window-and-send-keys.md`, part 2, read from its type definitions and not run). Rejected by ARD-P: it lives in one session and needs a wide terminal.

## Drawbacks

- Agent teams are experimental. Their switches and behavior may change with a Claude Code release.
- A team does not survive its lead, so a long piece of work depends on the handoffs of DSGN-M.
- Several sessions in one folder can still collide when a task's list of files is wrong.
- Every teammate costs tokens of its own, and each loads all instruction files and tools.
- The recent-first search picks by date after one fetch by relevance, so a weak note of this week is shown before a strong note of last month. Recent first is the owner's rule (ARD-J); the steps of widening were answered for the owner (ARD-V).
- One new teammate per task loads the instruction files and tools once per task, which costs more tokens than a teammate that takes several tasks, and the official page advises five to six tasks per teammate (<https://code.claude.com/docs/en/agent-teams.md>). The owner chose it for the trace (ARD-Q). What it costs is not measured; the field-test script records the tokens of each teammate.
- The gate stops every task for one blocking question (DSGN-H).
- The hook that refuses a task rests on a part of Claude Code that belongs to the experimental agent teams. It works on Claude Code 2.1.349 (QUES-N), and a later version may change it. Now a task that is not in the plan needs the plan changed first, even when the task is small.
- The command of a permission prompt is now sent to the owner's browser on this machine, where before it stayed in the terminal (ARD-AC).
- While a pop-up is open, tmux does not redraw the panes behind it (`../raw/research/2026-12-25-terminal-window-and-send-keys.md`, part 2), so the window is opened, used and closed, not left open.
- The window types into a pane. An answer sent at the wrong moment cannot be taken back, which is why every send reads the pane again first.
- The team marks on the Live page come from the database, which is filled when a session's reply is imported. A teammate in its first long turn shows without its mark.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A Claude Code update changes agent teams | The field test is run before each release of this feature. Four places depend on Claude Code's formats: the switches in the start command, the team and name on transcript lines, the shape of a team's name, and the task files under `~/.claude/tasks/` |
| A message from the lead makes a session do something the owner did not want | The rules of DSGN-E; the receiving session's own permission checks still apply |
| Started outside tmux in the mode `tmux`, Claude Code starts a second copy of the tmux program, called a server, for the teammates, and the owner's tmux start-up script then reopens every saved tmux session inside it | The start command uses the mode `auto`, which runs teammates inside the lead instead (<https://code.claude.com/docs/en/agent-teams.md>), and the owner's script now does nothing in any server but the everyday one (ARD-I) |
| The roster misses a teammate whose transcript was not imported yet | The session still shows on the page and in the brief, without its team mark, until its first reply is imported; a lead whose own row is missing is found among the running sessions by the team's name |
| Test sessions fill the database | The name prefix of Further Notes |
| A Claude Code update changes how a question or a permission prompt looks on the screen, and the window reads it wrongly | The window and the page share one reader, so one fix serves both; a screen the reader does not recognize is shown as "answer in its pane" and gets no keys |
| An answer goes to a session whose question has changed | The check before every send (DSGN-N); the keys go to one pane by its id |
| The diary and the tracker disagree | The newer one is shown and the date of the other is named (DSGN-M) |
| A lead hands out work it thought up | The skill's rule, and the plan's id on every task of the team's task list, which the owner sees on the Live page (PRD-P) |
| A lead closes the pane of an old teammate that was still doing something useful | The lead names the panes by id to the owner and closes one only after the owner said so (DSGN-K) |
| A line typed into a survivor's pane answers a question that stands there | `ww lead tell` sends only to an empty prompt line (DSGN-K) |
| Two leads hand out the same tasks in one checkout | The start command stops when a lead already runs there (DSGN-H) |
| The owner allows a command in the window without having seen it | The command is shown and is part of the mark; a command the screen cuts is answered in the pane; an answer that allows something from now on needs the key twice (DSGN-N) |
| A command that holds a secret is shown where it should not be | It goes only to the window and to a browser on this machine, and is kept nowhere (DSGN-N) |
| The hook refuses a task it should let through, and the lead cannot work | Its message names the rule and the id it looked for; the owner can start the lead without the hook, with `--no-task-hook` (DSGN-H) |
| A lead goes on against the gate or hands out a task the plan does not have | The hook refuses a task that is not labelled as the plan's when it is created; what it cannot see is listed in DSGN-H, and the task names on the Live page show it |
| A command, or a file that is changed, draws a second, harmless-looking prompt inside the box | The reader flags a prompt with a border-like line in its box, or with one at column 0 and as wide as the pane above its top, and such a prompt is answered in the pane (DSGN-N) |
| An update of Claude Code, Codex or OpenCode brings the model a new tool or sends the user's text along again, and a seat sees more than its text | `scripts/try_ask_tools.py` runs the trial of PRD-AO with the installed programs, by hand and without cost, before each release of this feature. The design part names the versions it passed with. For Codex the check finds a setting that no longer exists (DSGN-T). A new tool under a new name is found by the script only. A note at each seat whose tool is newer than the last trial was refused: the tools update themselves every few days, and a note that always stands there is not read |
| A key that the rules do not know, or a password that is one plain word in a sentence, is sent to a provider | The rules find only the usual forms, and the PRD says so (PRD-AQ). The owner can switch providers off (PRD-AX) |
| A project's file chooses a team whose seats send the text to a service the owner did not expect | It can only name the user's seats, it is read only in a project of the catalog, and `ww team show` prints which file the team came from (PRD-AW) |
| A session of Codex that was led astray, for example by a text it read, sends a private file to a model without a question | The owner accepted this for what a session has read (ARD-AX). The allowed form takes only files of the catalog's projects and of the temporary folder, and only seats (PRD-BC). `ask.off`, `llm.provider` and the rules for keys still hold, and `ww setup --remove` takes the rule out |
| A session of Codex uses the rule to run a program of its own outside the sandbox | No rule with an editable build or with settings inside a project, the tools start only from the paths the user saw, and what steers them lies where a session cannot write (DSGN-AB). A session that was started in the home folder can still change walter-worker itself; the question of setup warns of it |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | Does this feature stay at the top level in one piece, or become a sub-feature of walter-worker, or split into four? | Answered by the owner, 2026-12-25: a sub-feature of walter-worker, one set of documents (ARD-AE). Since 2026-12-26 at the top level again (walter-worker ARD-M) | Owner | no |
| QUES-B | Is the window 7 or 10 days, and how does it widen? | Answered for the owner: 10 days, then 30, then all; "nothing found" means no result (ARD-V) | Owner | no |
| QUES-C | What is the tech-lead folder called, where is it, and what is in it? | Answered by the owner, 2026-12-25: there is no such folder (ARD-M) | Owner | no |
| QUES-D | Do teammates take tasks from the team's task list or from the tracker? | The owner, 2026-12-25: the tasks come from the implementation plan only, and one task gets one new teammate that the lead shuts down. Answered for the owner: teammates take them from the team's task list, and the lead marks the tracker's ticket (ARD-Q) | Owner | no |
| QUES-E | After a lead ends, are old teammates reopened or replaced by default? | Answered for the owner: replaced, after each survivor wrote its handoff; reopening stays possible by hand (ARD-W) | Owner | no |
| QUES-F | Are the Live page requirements written here or in the analytics-dashboard PRD? | Answered for the owner: what this feature adds is written here, the rest there (ARD-Y) | Owner | no |
| QUES-G | How is each success metric verified? | Answered for the owner: the three kinds in Testing Decisions (ARD-Z) | Owner | no |
| QUES-I | Is the first version cut right? | Answered by the owner, 2026-12-25: this round builds the seven things of ARD-T | Owner | no |
| QUES-H | Is a terminal version of the Live page built? | The owner, 2026-12-25: yes, a small window with a tab per session, in which questions and permission prompts are answered directly. Answered for the owner: it is a tmux pop-up, with the count in the status bar (ARD-P) | Owner | no |
| QUES-J | Does the owner overturn any decision that was answered for the owner (ARD-V, ARD-W, ARD-X, ARD-Y, ARD-Z, ARD-AB, and the marked parts of ARD-M, ARD-O, ARD-P, ARD-Q, ARD-S)? | The owner was shown each of ARD-M to ARD-Z on 2026-12-25. The owner then stated two rules of ARD-Q in person (the plan as the only source of tasks; one new teammate per task, shut down by the lead). ARD-W was revised after a question of the owner's and is still answered for the owner. ARD-AB was made after the review; the owner accepted it, and the details marked so in ARD-AC and ARD-AD, on 2026-12-26, and those of ARD-AF and ARD-AG on 2026-12-27. All stand until the owner says otherwise | Owner | no |
| QUES-K | Does a lead started anew, not resumed, see the old team's members in Claude Code's list of sessions? Does a member that survived obey a line typed into its pane and write its handoff? Can a lead and a reopened old teammate send each other messages between sessions? And when a teammate asks for a permission, which session do the Live records show as waiting, and on which pane does the prompt stand? | Answered by the field run of 2026-12-26 (Claude Code 2.1.349, TST-AJ and TST-AK). No: a survivor is not in the new lead's list. Yes: both survivors wrote their handoffs after `ww lead tell`. Yes, both ways, by name; a message to the session's id failed. The lead is shown as waiting and the prompt stands in the lead's pane; the teammate is shown as working. DSGN-K stays as it is | AI | no |
| QUES-L | Should a hook of Claude Code enforce the gate and the rule that tasks come from the plan? The review of 2026-12-25 found that both were rules only: text in a skill and a check in the start command | The owner, 2026-12-25: yes, in this round (ARD-AD). The session had recommended to wait for the field case TST-Q. Built by IMPL-T (DSGN-H) | Owner | no |
| QUES-M | The review found two weaknesses of permission prompts that the page has too: the command is not shown, and two like prompts in a row cannot be told apart. Is the mark made stronger and the command shown, on the page and in the window, before the window answers permission prompts? | The owner, 2026-12-25: yes (ARD-AC). Answered for the owner: the command goes only to this machine and is kept nowhere, and a command the screen cuts is answered in the pane. Built by IMPL-S (DSGN-N) | Owner | no |
| QUES-N | Does a `TaskCreated` hook given inside `--settings` run, for the lead and for a teammate in a pane of its own? Do the lead's tasks go through the tool the hook watches? What does it get, does a refusal stop the task, and what happens when the hook itself fails? | Yes, tried with real sessions of Claude Code 2.1.349 on 2026-12-25 (`../raw/research/2026-12-25-task-hook-trial.md`). The hook runs for a task the lead creates and for one a teammate creates, in a pane or inside the lead. It gets the title as `task_subject` and the folder as `cwd`; `teammate_name` is there only for a teammate. Exit code 2 stops the task, and the session sees the hook's message as the tool's error. A hook that crashes, runs out of time or cannot be started lets the task through without a word; with `"onFailure": "block"` it refuses. A title changed afterwards and the start of a teammate do not run the hook. So the hook stays in the start command's settings and is installed nowhere else | AI | no |
| QUES-O | How does Claude Code 2.1.349 draw the box of a permission prompt in the cases DSGN-N needs: a command of several lines, a command taller than the pane, a change to a file, a tool whose prompt has no box, and a command that itself holds lines like the borders? Does Claude Code shorten a long command, and how far up can the pane's earlier lines be read? | Answered by the trial of IMPL-U, `../raw/research/2026-12-25-permission-prompt-screens.md`; the screens are `perm_*.txt` under `tests/python/fixtures/live_answers/`. Commands and file changes have a box; of the tools tried, only the start of a workflow has none. Border-like lines of a command have a bar before them; those in a wrapped line of a file have nothing before them, and fooled the reader as it was before IMPL-S. A command is not shortened, up to 200 lines. The start of a prompt taller than the pane can be read from the pane's earlier lines in the default screen mode, and not at all in fullscreen mode. DSGN-N is corrected by this. Not seen: whether an answered tall prompt stays in the earlier lines, and a teammate's prompt in the lead's session | AI | no |
| QUES-P | Does the Slack half of the skill `lead-watch` work in practice? | Open: no Slack MCP server is connected on this machine (seen 2026-12-27), so that half of the skill was not tried | Owner | no |
| QUES-Q | With `llm.provider: off`, may a seat of Claude Code be asked? | Answered by the owner, 2026-12-28: yes, only Codex and OpenCode are refused (ARD-AX). A machine that sends nothing at all has `anthropic` in `ask.off` besides | Owner | no |
| QUES-R | Does the owner overturn one of the other details that were answered for the owner, in ARD-AR, ARD-AU and the details of the rule in ARD-AX? | They stand until then. The ones that needed the owner were QUES-Q, QUES-V, QUES-W and QUES-X, and are answered | Owner | no |
| QUES-S | Do the calls of DSGN-U to DSGN-W work with the real services, and does PRD-AO hold there? | Yes, answered on 2026-12-28 with two short calls for each tool. OpenAI accepts a request of Codex with the changed catalog, and Anthropic accepts `claude-opus-5-6` from Claude Code 2.1.349. A text that asked for a file in six ways was answered "NO FILE" by one model of each tool. A long text at the level `high` was not tried with Claude Code and Codex | AI | no |
| QUES-T | Does `ww ask` work from inside a real session of Codex and of OpenCode, and does Codex's sandbox set `CODEX_SANDBOX_NETWORK_DISABLED`? | Partly. From the command tool of a real session of Claude Code all three calls worked (2026-12-28). Codex 0.180.0 sets the variable to 1 for every command in its usual mode, also for one that a rule lets run outside the sandbox, so `ww ask` needs a second sign (DSGN-Z). How that sign looks inside the sandbox was not seen, because the sandbox does not start on the owner's machine. A real session of OpenCode read the help, started the call in the background and got its answer (2026-12-28). A session of Codex with a real model is still to be tried, with a person who allows the call | AI | no |
| QUES-U | How does the seat `astra` get to work on the owner's machine? | Answered on 2026-12-28: the owner logged Codex in with an API key and updated it to 0.180.0, whose built-in list has `gpt-6.3-astra`. It answered two real calls that day (QUES-S) | Owner | no |
| QUES-V | May `ww ask` run outside Codex's sandbox for good, by a rule in Codex's settings? | Answered by the owner, 2026-12-28: yes, without a question each time, against the recommendation (ARD-AX). `ww setup` writes the rule (PRD-BC, DSGN-AB). It is built last, and until then Codex asks (IMPL-AN) | Owner | no |
| QUES-W | May a project's own file choose which seats its texts go to? | Answered by the owner, 2026-12-28: yes, for a project in the catalog and among the seats that are not switched off (ARD-AX) | Owner | no |
| QUES-X | May a seat of Codex be used although Codex sends its own `AGENTS.md` along? | Answered by the owner, 2026-12-28: yes, and the check and the facts say so (ARD-AX). On that day the owner's machine had no such file | Owner | no |
| QUES-AD | How long does a finished asked model stay on a folded card? | Decided by the lead session, 2026-12-28: one hour as a number, and 48 hours as a line on the open card (PRD-BG). The owner sees it on the sample pages (IMPL-AT) | Owner | no |
| QUES-AE | May the free label `--about` be kept, which can hold a private word? | Decided by the lead session, 2026-12-28: yes, at most 200 characters, without keys, never on the dashboard (PRD-BE) | Owner | no |
| QUES-AF | Are calls from a plain terminal, without a session, recorded too? | Decided by the lead session, 2026-12-28: yes, on no card, only in the command's output (PRD-BF) | Owner | no |
| QUES-AG | Does the owner overturn a detail of ARD-BA, ARD-BB or ARD-BC, or an answer to QUES-AD to QUES-AF? | They stand until then | Owner | no |

QUES-A to QUES-I were talked through on 2026-12-25 in the feature's map in the tracker, cicidi/agent-job-tracker#102. Each question, and each further one that came up in the talk, had an issue of its own (#103 to #109, #113 to #118, #123, #124), and every one of those issues is closed. No question is marked blocking, so the gate of DSGN-H lets this feature's own plan be worked.

## Reversibility

Everything here can be taken out without loss. `ww lead brief` reads and prints, and so does `ww lead reopen` unless `--run` has it start the session in tmux. `ww lead start` starts Claude Code and changes no file. The skills can be removed. Agent teams and the hook that refuses a task are switched on per session by the start command, so not using the command turns them off. `ww lead inbox` reads, and writes only the keys of an answer the owner gave. Outside the repository these things are changed: three empty-by-default columns in the analytics database under `~/.ww/` (they can stay), the small files that remember which peers a session was told (they can be deleted), the handoff diary in each checkout's `docs/state/` (a file the owner may delete), the guard line in the owner's tmux restore script, whose backup is beside it, and the two tmux lines of DSGN-N when the owner adds them. Two things cannot be taken back once done: a key typed into a session's pane, and a pane that a lead closed (DSGN-K).

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Can a teammate work in another folder? | AI 查 | No: `../raw/research/2026-12-25-agent-teams-field-test.md`, run 3 |
| Can a resumed lead reach teammates that survived? | AI 查 | No: same file, run 1 |
| Why was the task list missing? | AI 查 | <https://code.claude.com/docs/en/tools-reference.md#task-tool-availability> |
| Do teammates load `CLAUDE.local.md`? | AI 查 | Yes: same file, run 3 |
| Does a session-start hook see a teammate's team and name? | AI 查 | UNKNOWN; the design reads them from the transcript instead |
| Behavior in WezTerm and in iTerm2 on macOS | AI 查完人决定 | UNKNOWN: not tested |
| What happens to teammates when the lead's terminal window is closed | AI 查 | UNKNOWN: only a forced kill was tested |
| How many sessions at once, and the token cost | 人决定 | UNKNOWN: no measurement; the official page advises three to five teammates |
| Whether a message from another session is held for approval by the receiving session | AI 查 | Delivered in run 3. The rule is on the official page: delivered, held or refused, by the receiver's `crossSessionInbound` setting or else by both sessions' permission modes (<https://code.claude.com/docs/en/cross-session-messaging.md>); see DSGN-E |
| Split and placement, window, folder, task source, recovery, page, verification, terminal version, first version | 人决定 | QUES-A to QUES-I, answered: ARD-M to ARD-Z |
| Can an answer be typed into a waiting session from outside? | AI 查 | Yes for a sentence and for a numbered choice: `../raw/research/2026-12-25-terminal-window-and-send-keys.md`, part 1 |
| Can a permission prompt be answered from outside on Claude Code 2.1.349? | AI 查 | Yes: three prompts were answered from the terminal window in the field run of 2026-12-26 (TST-AK) |
| Can a tmux pop-up hold a program with keys, and switch to a pane from inside? | AI 查 | Yes, tried on a tmux server of its own: same file, part 2 |
| Does a new lead see the old team's members, does a survivor obey text typed into its pane, can a reopened old teammate be messaged, and where does a teammate's permission prompt show? | AI 查 | No; yes; yes, by its name; in the lead's pane: QUES-K |
| Can a hook refuse a task that is not in the plan? | AI 查完人决定 | The official page says so (<https://code.claude.com/docs/en/agent-teams.md>); the owner decided to build it (ARD-AD). Tried with real sessions, and it does: QUES-N, `../raw/research/2026-12-25-task-hook-trial.md` |
| How does Claude Code 2.1.349 draw the box of a permission prompt: a command of several lines, one taller than the pane, a change to a file, a tool with no box, a command that holds border-like lines? | AI 查 | Captured from real sessions: QUES-O, DSGN-N, `tests/python/fixtures/live_answers/perm_*.txt` |
| Can two permission prompts be told apart from the screen, and is the command shown? | AI 查完人决定 | Yes since IMPL-S, except two with the very same command (DSGN-N). Before it, no: the reader left the box out (`src/ww/dashboard/answers.py`, the comment at its top and the function `read_dialog`, at commit fbd779b). The owner decided to change it (ARD-AC) |
| Does a secret in a command reach another machine once the command is shown? | AI 查 | No by design: the command goes only to this machine (DSGN-N); the page already tells this machine from others before it takes an answer (analytics-dashboard design, DSGN-DI) |
| What does one teammate per task cost in tokens? | AI 查 | UNKNOWN: no measurement; the field-test script records it (IMPL-I) |
| Is a key sent to a pane in copy mode, or to a window with synchronized panes, taken by the right program? | AI 查 | No, by tmux 3.4's source as read by the review of 2026-12-25 (`cmd-send-keys.c`, `window.c`); not tried here. DSGN-N refuses both |
| Does an instruction file in the folder of checkouts reach the sessions below it? | AI 查 | Yes, seen on this machine on 2026-12-25: session f6a4fba2, started in the checkout `walter-worker-swarm`, was given the `CLAUDE.local.md` of the folder above it, `walter-worker-worktrees`, together with the checkout's own |
| Does the owner overturn a decision that was answered for the owner? | 人决定 | QUES-J |
| Can each of the three tools be called so that a model sees only the text? | AI 查 | Yes, against a stand-in and in two short calls to the real services for each tool: `../raw/research/2026-12-28-ask-tools-trial.md` (QUES-S). One file of Codex is the exception (QUES-X) |
| Does a call work from inside a real session of Codex and of OpenCode? | AI 查 | UNKNOWN; from one of Claude Code it does (QUES-T) |
| `llm.provider: off` and Claude's seats, a lasting rule for Codex, a project's choice of seats, Codex's own `AGENTS.md`, and the other details of ARD-AR and ARD-AU | 人决定 | QUES-Q, QUES-V, QUES-W, QUES-X, QUES-R |
| Which session does a command of Codex, of OpenCode or of an agent started by them belong to? | AI 查 | Tried: `../raw/research/2026-12-28-session-ids-trial.md` |
| Does a Codex older than 0.180.0 set `CODEX_SESSION_ID`? | AI 查 | UNKNOWN: not tried. Without it, a call of a started agent stands on no card |
| Does a lock on a file tell on macOS that a killed call is gone? | AI 查 | UNKNOWN: not tried there; on Linux yes (DSGN-AE) |
| How long finished lines stay, the label `--about`, calls without a session, and the details of ARD-BA to ARD-BC | 人决定 | QUES-AD to QUES-AG |
| What a lead does when the plan itself is wrong | 人决定 | It asks the owner and the plan is changed first (DSGN-I, ARD-Q) |

## Glossary

| Term | Meaning |
|---|---|
| Agent team | An experimental Claude Code feature: one session starts others, messages them and shares a task list with them |
| Analytics database | The SQLite file `~/.ww/analytics/analytics.db` in which walter-worker keeps one row per session, with its messages and tool calls |
| Brief | What `ww lead brief` prints for one feature: its checkout, where it stands and its sessions |
| Checkout | One folder holding a working copy of a repository on one branch; git calls an extra one a worktree. One checkout holds one feature |
| Facts | The lines the session-start hook gives a new session about its feature: the checkout, the branch, the other sessions, the documents and the latest decisions. `ww feature facts` prints them |
| Feature | A named piece of work in walter-worker, with its own spec documents |
| Feature block | The part of a checkout's `CLAUDE.local.md` that names the checkout's active feature |
| Folder of checkouts | The folder `<project>-worktrees` that holds one checkout per feature of a project and is not a checkout itself. No lead is started there |
| Gate | The check that keeps a lead from handing out work while the design has a blocking open question. The start command makes it, and a hook makes it again for each task |
| Handoff | A few lines a session writes before it stops: what it did, what is left, what it learned |
| Handoff diary | The file `docs/state/handoff.md` in a checkout, to which every handoff of the feature is added |
| Hook | A script Claude Code runs at a fixed moment, such as when a session starts or a reply ends |
| Importer | The part of walter-worker that reads each session's transcript into the analytics database |
| Lead | The session that leads one feature: it works in the feature's checkout and starts the team there. "Worktree lead" means the same |
| Live page | The dashboard page that shows the sessions running now, one card each |
| Live records | The small files in which the hooks keep each running session's state (`working`, `waiting` or `idle`), its folder and its last question. The Live page, the brief and the terminal window read them |
| Mark (of a question) | A short text made from a question and its answers, and for a permission prompt from its command too. The page and the window compare it before a key is sent, to see that the session still shows the question the owner saw |
| Pane | One terminal inside a tmux window |
| Permission prompt | The question Claude Code shows before it runs a tool that its settings do not allow outright |
| Pop-up | A window that tmux draws over the current pane for one program and removes when the program ends |
| Project catalog | walter-worker's list of the owner's projects and their folders |
| Provider | The service that receives a text for a model, such as `anthropic` or `deepseek` ([asking other models](../prd/walter-worker-swarm-prd-asking-models.md)) |
| Roster | The record of which session started in which folder and belonged to which team. The checkout and the feature of that folder are worked out when the roster is read |
| Seat | A tool, a model and an effort level under a short name, such as `astra`. `ww ask` sends a text to it |
| Skill | A file of instructions Claude Code loads when a task fits its description |
| Teammate | A session started by a lead as a member of its team |
| Teammate mode | The Claude Code option that says where teammates run: `auto`, `tmux` or `in-process` |
| Status bar | The line at the bottom of a tmux window; it can show the output of a command |
| Tech lead | Until 2026-12-26, a session that looked after all features of a project. There is none any more (ARD-AF) |
| Terminal window | The program `ww lead inbox`, shown in a pop-up: the questions that sessions wait on, one tab per session |
| tmux | A program that keeps several terminals in one window and keeps them running when the window closes |
| Tracker | The place where the owner's tickets and progress notes are kept: issues of a private GitHub repository |
| Transcript | The file in which Claude Code records one session's conversation |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | First draft: DSGN-A to DSGN-L, QUES-A to QUES-H |
| 0.3 | 2026-12-25 | After the spec review `../raw/review/2026-12-25-spec-review-walter-worker-swarm-gaps.md`: permissions, limits of the brief and of reopening, the folder's `CLAUDE.local.md` and no catalog entry, card order back to ARD-CT, sources, glossary, QUES-I |
| 0.2 | 2026-12-25 | As built: `closed_at` as last activity, the wider fetch of the search, `coworker lead folder` and the README, the facts command carries the peers, two additions to the Live page, the mock for QUES-H |
| 0.3 | 2026-12-25 | DSGN-H, DSGN-I: the start command and the skill check the checkout first; a folder of checkouts asks which one (PRD-R) |
| 0.4 | 2026-12-25 | After the owner's interview (ARD-L to ARD-Z): one tech lead per project and no tech-lead folder (DSGN-A, DSGN-B, DSGN-D), the printed start command and the gate (DSGN-H), the lead's rules (DSGN-I), peers told again (DSGN-J), the steps after a lead ended (DSGN-K), new DSGN-M, DSGN-N and DSGN-O; the sentence that the page never runs a command is corrected; QUES-A to QUES-I answered, new QUES-J and QUES-K |
| 0.5 | 2026-12-25 | After the spec review `../raw/review/2026-12-25-spec-review-walter-worker-swarm-rework.md` (ARD-AB): the window sends through the page's answer entry; the tech-lead case comes before a feature named in the folder; the handoff's writing, reading and task handoffs; `coworker lead tell` and pane ids in the steps after a lead ended; one lead per checkout; the gate fails closed; the window's keys, folder and two checks; rework under the same task; QUES-L and QUES-M |
| 0.6 | 2026-12-25 | The owner answered QUES-L and QUES-M with yes (ARD-AC, ARD-AD): a hook refuses a task that is not from the plan or that comes while a question blocks (DSGN-H); a permission prompt shows its command, and the mark covers it, before the window answers one (DSGN-N); QUES-N |
| 0.7 | 2026-12-25 | After the review of those two answers `../raw/review/2026-12-25-spec-review-walter-worker-swarm-owner-answers.md`: the hook checks a task's label, with a form for a session's own steps, and what it cannot see is stated; a task is open unless done or dropped; the reader offers no answer for a prompt it cannot be sure of; the page waits a moment on a new prompt; QUES-O; the trials come first (IMPL-U) |
| 0.8 | 2026-12-25 | After the trial with real permission prompts `../raw/research/2026-12-25-permission-prompt-screens.md`: QUES-O answered; DSGN-N says which line is a border, flags what the reader does not know, and names fullscreen mode, the workflow, the fetch and the plan |
| 0.9 | 2026-12-25 | After the trial of the task hook `../raw/research/2026-12-25-task-hook-trial.md`: QUES-N answered; DSGN-H gives the hook `"onFailure": "block"`, without which a hook that fails lets the task through |
| 1.0 | 2026-12-25 | DSGN-M, found while IMPL-O was built: an entry that was on the tracker once is never sent again by itself; the time line names the feature; the diary is kept out of git |
| 1.1 | 2026-12-25 | DSGN-H, found while IMPL-M was built: the check for another lead leaves out the session that runs it |
| 1.2 | 2026-12-26 | DSGN-H, found while IMPL-T was built: what two upgrades do to a running lead's hook |
| 1.3 | 2026-12-26 | DSGN-K, found while IMPL-R was built: a question in plain words does not stop `lead tell`, and is named; which names count |
| 1.4 | 2026-12-26 | DSGN-N, as built by IMPL-P: scroll keys, the rules against a key that was not meant, one more reading before the key. DSGN-K, found while IMPL-R was built: how a teammate in a pane is found |
| 1.5 | 2026-12-25 | QUES-A: a sub-feature of walter-worker (ARD-AE) |
| 1.6 | 2026-12-26 | DSGN-J, as built by IMPL-R (29f18662): a session's own team coming or going is no news to it |
| 1.7 | 2026-12-26 | After the field run with real sessions: QUES-K answered; DSGN-K, the line with a session's name below its dialogs |
| 1.8 | 2026-12-26 | One lead per feature, and no tech lead of a project (ARD-AF): the solution, DSGN-A, DSGN-B, DSGN-D, DSGN-E, DSGN-H, DSGN-I and DSGN-L |
| 1.9 | 2026-12-26 | DSGN-N: the key passes the terminal it was pressed in |
| 1.10 | 2026-12-26 | The clauses name the new requirements PRD-AF |
| 1.11 | 2026-12-26 | DSGN-H: a hook moves the panes of the teammates into a tmux session of their own (ARD-AG); the hint for a wider lead is gone |
| 1.12 | 2026-12-26 | DSGN-J: the setting `hooks.peers` |
| 1.13 | 2026-12-26 | DSGN-F: a session that cannot be resumed is refused; a tmux session of the same name gets a window |
| 1.13.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.14.0 | 2026-12-27 | DSGN-N: the window says when the sessions cannot be read, and why |
| 1.14.1 | 2026-12-27 | Outdated statements corrected. QUES-J: the owner accepted ARD-AB and the marked details of ARD-AC and ARD-AD. DSGN-K: the lead also looks at the teammates' own tmux session (ARD-AG). DSGN-M: one skill, not two. DSGN-M, DSGN-N, QUES-O and the table of sub-questions: what was called today's reader is the one before IMPL-S. Drawbacks: handoffs are in DSGN-M. QUES-K: `ww lead tell`. In this table two rows of 2026-12-25 carry the version 0.3, and the one about the spec review stands above 0.2 |
| 1.15.0 | 2026-12-27 | DSGN-G, DSGN-H: a lead that used `/clear` keeps its teammates; the lead is the session that started them |
| 1.16.0 | 2026-12-27 | DSGN-H: the teammates' panes share the window evenly, and again when one leaves (ARD-AG). QUES-J: the owner accepted the details of ARD-AF and ARD-AG |
| 1.17.0 | 2026-12-27 | DSGN-P: a lead watches a source (ARD-AH); QUES-P |
| 1.17.1 | 2026-12-27 | DSGN-P: how a session's comment is known, and capitals of a label |
| 1.18.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 1.19.0 | 2026-12-27 | DSGN-P: replies on pull requests and closed issues |
| 1.20.0 | 2026-12-28 | DSGN-L: a lead without teammates is marked too |
| 1.21.0 | 2026-12-27 | DSGN-J: the hook reads files and starts no program |
| 1.22.0 | 2026-12-28 | DSGN-Q: tasks for Claude Code and Codex (ARD-AI) |
| 1.22.1 | 2026-12-28 | DSGN-Q: comments of other accounts claim and give back nothing |
| 1.23.0 | 2026-12-28 | The part on asking other models, DSGN-R to DSGN-AA; QUES-Q to QUES-U; three risks and two terms (cicidi/walter-worker#272) |
| 1.23.1 | 2026-12-28 | QUES-S and QUES-U: the first calls to a real service |
| 1.23.2 | 2026-12-28 | QUES-V: a lasting rule for Codex; QUES-U answered |
| 1.24.0 | 2026-12-28 | DSGN-P: the lead hands out every piece, where the teammate works, and the command that merges (ARD-AW); a sentence in DSGN-I |
| 1.24.1 | 2026-12-28 | DSGN-P: a bot's comment is no answer, as the text already said "a person" |
| 1.25.0 | 2026-12-28 | After the review by Fable and the first real calls: QUES-S answered, QUES-Q turned round, QUES-W and QUES-X new; three questions block the tasks of the part on asking models; the risk of an updated tool |
| 1.26.0 | 2026-12-28 | QUES-Q, QUES-V, QUES-W and QUES-X answered by the owner (ARD-AX), so no question blocks; the risk of the rule for Codex |
| 1.27.0 | 2026-12-28 | The risks of the rule for Codex after Fable's look; QUES-V: it is built last |
| 2.0.0 | 2026-12-28 | DSGN-H, DSGN-I: a missing spec is a hint; the gate and the hook without a design or a plan (ARD-AY) |
| 3.0.0 | 2026-12-28 | DSGN-P, DSGN-Q: one rule for a claim in both commands; the claim of a colleague counts; a session's words and mark count from the owner's account only (cicidi/walter-worker#298) |
| 3.1.0 | 2026-12-28 | DSGN-P, DSGN-Q: an issue left to an old claim is offered again; all comments of a claimed issue are read |
| 3.1.1 | 2026-12-28 | QUES-T: a real session of OpenCode was tried |
| 3.2.0 | 2026-12-28 | The part on the record of asked models, DSGN-AC to DSGN-AH; QUES-AD to QUES-AG (cicidi/walter-worker#277, ARD-BB) |
| 3.2.1 | 2026-12-28 | QUES-AG: ARD-BC |
| 3.2.2 | 2027-01-02 | DSGN-D: detect checkout containers by their contents, with an exception for a registered project with an active feature and one child checkout (cicidi/walter-worker#478) |
| 3.3.0 | 2027-01-01 | DSGN-P: a review by another agent before every merge, the owner's reviewer first, who fixes, and four more kinds of reply a pull request waits on; DSGN-F: `--run` (ARD-BD) |
| 3.4.0 | 2027-01-02 | DSGN-P: whole lists, the time a review was sent, whole marks, any reviewer's mark, `<reviewer>` in the merge; DSGN-F: `--run` by a name only in this checkout (ARD-BD) |
| 3.5.0 | 2027-01-02 | DSGN-P: the review lead, its labels, its rounds, the clean-up and the update after the merge (ARD-BI) (one edit over the limit, agreed by the user: SDD ARD-ED) |
| 3.6.0 | 2027-01-02 | DSGN-P, DSGN-Q: the identity line and the last worker; DSGN-F: sessions of Codex and OpenCode, and `--say` (ARD-BJ) (edits over the limit, agreed by the user: SDD ARD-ED) |
