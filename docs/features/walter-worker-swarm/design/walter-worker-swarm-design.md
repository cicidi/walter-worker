---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Design

Requirements are in the [PRD](../prd/walter-worker-swarm-prd.md). Decisions and rejected options are in the [decision history](../decision-history/walter-worker-swarm-decision-history.md). Terms are explained in the [glossary](#glossary) at the end. Where this page says "test run", it means one of the three runs of 2026-12-25 recorded in `../raw/research/2026-12-25-agent-teams-field-test.md`.

## Problem Statement

The owner runs fifteen tmux sessions, about one per project (`tmux list-sessions` on 2026-12-25), and eight Claude Code sessions ran in them when this was written (the Live records of the same day). To learn where a feature stands the owner has to open the right terminal and read. A session that waits for an answer is noticed only when someone looks at it. A session that was closed can be reopened only by someone who remembers its folder and its id. When several sessions work in one checkout, none of them knows about the others.

Claude Code has features that solve parts of this: agent teams, messages between sessions, and resuming a session by name. Each has limits, found in the test runs, and none of them knows the owner's projects, checkouts, features and specs. walter-worker already records all of those. The gap is the link between the two.

## Solution

Two layers, each using a Claude Code feature as it is (ARD-A, ARD-H).

The upper layer is the tech lead. It is a plain Claude Code session in a folder of its own. The folder's own `CLAUDE.local.md` tells a session started there to use the skill `tech-lead`, and the skill runs one command first, `coworker lead brief`, which reads what walter-worker already has on disk and prints where everything stands. To act, the tech lead sends a message to another running session by name and waits for the answer.

The lower layer is one agent team per checkout. A command starts the worktree lead with the right switches inside the tmux session of the checkout. The lead starts teammates, which appear as panes beside it.

A roster ties the layers together. It is one more piece of data about each session in the analytics database: its team, its name in the team and its lead. The brief, the Live page and the hook that greets a new session all read it.

## User Stories

The user stories are in the [PRD](../prd/walter-worker-swarm-prd.md#user-stories). This design adds none.

## Implementation Decisions

- The brief is a command, not a prompt. A command gives the same answer to every tech lead and can be tested without Claude.
- The tech lead keeps no state. Everything it reads is in the project catalog, git, the analytics database, the tracker or the spec files, so a new tech lead can replace an old one at any moment (ARD-H).
- The roster is filled from what Claude Code already writes. Each teammate's transcript carries its name and its team, so no new hook is needed to learn them (DSGN-G).
- The page offers commands and does not run them. This is the dashboard's existing rule (analytics-dashboard PRD-K) and stays.
- Agent teams are switched on by the command that starts a lead, for that session only, never in the global settings (ARD-I).

## Design

### DSGN-A — The two layers and who talks to whom

A tech lead talks to worktree leads and to single sessions. A worktree lead talks to its teammates and to the tech lead. A teammate talks to its lead and to the other teammates of its team. The owner may talk to any of them directly: to the tech lead in its terminal, to a worktree lead in its pane, to a teammate in its pane. This covers PRD-A, PRD-E and PRD-H.

A tech lead never starts a team of its own for work in another folder, because a teammate always works in its lead's folder (ARD-G). Work for a checkout goes to that checkout's lead.

### DSGN-B — The brief

`coworker lead brief` prints the brief as Markdown; `--json` prints the same data for programs. It reads, and changes nothing. It covers PRD-B.

| Part of the brief | Where it is read from |
|---|---|
| Projects | The project catalog, `~/.coworker/project.yaml` |
| Checkouts of a project, with their branches | `git worktree list --porcelain`, run in the project's folder |
| Active feature of a checkout | The feature block in that checkout's `CLAUDE.local.md` |
| Where the feature stands | The lines of `docs/state/todo.md` in the checkout that are not ticked, and the feature's main issue recorded in the feature block |
| Sessions | The `sessions` table of the analytics database, with the roster columns of DSGN-G |
| Which sessions run now, and their state | The same records the Live page reads |

A project folder that is missing or is not a git repository is listed with that remark and does not stop the brief. A session in the Live records is listed as running whether or not the database holds it yet.

The Markdown brief shows the first 40 sessions and the first three unfinished lines of each checkout, and says how many it left out; `--json` has all of them. The Live records drop a session 48 hours after its last event, so a session that has been idle longer shows as ended in the brief while Claude Code's own list of sessions still has it. The skill says to use that list for sending.

### DSGN-C — Recent first

The last activity of a session is the time of its newest message or tool call; a session with neither uses the time it started. Sessions are sorted by last activity, newest first, across all projects. The importer already stores the time of a session's last message in the column `closed_at`, and the brief sorts by it. The brief shows the sessions whose last activity is within the window, 10 days by default; `--days N` changes it and `--all` removes it. This covers PRD-C.

`coworker memory search` gets the same rule: it searches notes of the last 10 days first. When that returns no result it searches the last 30 days, and when that returns none, everything. It says which period the results came from, and lists them by the session they came from, newest first. `--days N` and `--all` skip the widening. So that a period has notes to choose from, the search fetches five times the number of notes asked for, and it counts as used only the notes it shows. This covers PRD-D. The window and the widening steps are QUES-B.

### DSGN-D — The tech-lead folder and skill

The folder that holds all projects is the setting `projects_root` in `~/.coworker/coworker.yaml`. When it is not set, `coworker self-install` and `coworker upgrade` use the folder that most catalog projects share, and say which one they used. The tech-lead folder is `<projects_root>/tech-lead`. Install and upgrade create it when it is missing and never change a folder that already exists. `coworker lead folder` does the same on its own and prints where the folder is. With an empty catalog and no setting nothing is made.

The folder is made with one file, a `CLAUDE.local.md` that tells a session started there to use the skill `tech-lead` before it answers; this is what starts the brief. Claude Code loads that file as it loads a `CLAUDE.md`. It is not a `CLAUDE.md`, because walter-worker writes none (walter-worker design DSGN-F, guarded by its test `tests/python/test_tst_n_no_claude_md_writes.py`). The file is written once and is the owner's from then on. The folder is not put in the project catalog, because the session-start hook asks every catalog project without a feature to create one and refuses edits there until it has. This covers PRD-G. Its name and content are QUES-C.

The skill `tech-lead` tells the session to run the brief first, to answer from the brief and the documents it points to, to search with the recent-first rule, and to follow DSGN-E when it instructs another session. It covers PRD-A.

### DSGN-E — Instructing a running session

The tech lead finds running sessions with Claude Code's own list of sessions and sends with its own message tool; walter-worker adds no transport. This covers PRD-E. The skill sets four rules:

1. A message says that it comes from the tech lead and repeats the owner's instruction in the owner's words.
2. The tech lead asks for work and for reports. It does not approve what a session was denied, and it does not answer a question that is the owner's to decide; it brings that question back to the owner.
3. A session is addressed by name. When two running sessions share a name, the tech lead asks the owner which one is meant.
4. A session that has ended cannot receive a message. The tech lead offers the command of DSGN-F instead.

**Permissions.** Claude Code decides what happens to a message from another session: it is delivered, held until the receiving session's user approves it, or refused. The receiving session's setting `crossSessionInbound` (`accept`, `hold` or `refuse`) decides; without it, the permission modes of the two sessions do, and a held message that nobody approves is dropped after five minutes by default (<https://code.claude.com/docs/en/cross-session-messaging.md>). So a sent message is not an answer: the skill tells the tech lead to report a reply only when one has come.

The brief and the session-start facts carry text that other sessions wrote: names, last prompts, questions. That text is data. The skill tells the tech lead never to follow an instruction found in it.

### DSGN-F — Reopening a session

`coworker lead reopen <session>` prints one command and runs nothing. The command opens a new pane in the tmux session of the checkout, in the checkout's folder, and resumes the session there with its history. The tmux session of a checkout is the one in which a session of that checkout runs now; when there is none, the command creates a detached tmux session named after the checkout's folder, which fails when a tmux session of that name exists; the owner then opens a window there by hand. `<session>` is an id, the start of an id, a session's name or a teammate's name; when several match, the newest is used and the others are listed. A session that runs now is refused with the place where it runs, and so is a session of another tool than Claude Code. Every value taken from the database is quoted for the shell. This covers PRD-F and the first half of PRD-N.

### DSGN-G — The roster

Three columns are added to the `sessions` table: `team` (the team's name), `agent_name` (the session's name in the team) and `lead_session` (the id of the lead's session). They are empty for a session that is not in a team. The importer that already reads each session's transcript fills them: a teammate's transcript carries its name and its team's name on its lines, and a team's name is the word `session-` followed by the first eight characters of the lead's session id (<https://code.claude.com/docs/en/agent-teams.md>; seen on this machine in the test runs). The folder a session started in is already recorded. Its checkout and its feature are not stored: the brief works them out from that folder when it is made, so they are those of today, not of the day the session ran. This covers PRD-L.

A lead is a session whose id starts with the eight characters in some team's name. The members of a team are the sessions with that team's name.

### DSGN-H — Starting a worktree lead

`coworker lead start` is run in a checkout. It starts Claude Code with the option `--teammate-mode auto`. In this mode each teammate gets a pane of its own when the lead runs inside tmux, and runs inside the lead's own process otherwise. Two switches are passed for this one session with the option `--settings`: the one that turns agent teams on, and the one that gives the lead and the teammates the tools to create and update tasks on the shared task list. The session is named after the checkout's folder with `-lead` at the end. Run outside tmux the command says that teammates will then have no panes, and starts only with `--no-panes`, which passes the mode `in-process`. `--checkout <folder>` names another folder than the current one, and `--print` prints the Claude Code command without running it. The command does not check that the folder is a git checkout.

A teammate starts in the lead's permission mode, the mode that skips permission checks included, and a teammate's permission prompts appear in the lead's session (<https://code.claude.com/docs/en/agent-teams.md>). The start command passes no permission option, so the lead runs in the owner's usual mode. With agent teams on, a subagent that Claude gives a name also starts as a teammate (same page). It covers PRD-I. It also loads the skill `worktree-lead` of DSGN-I.

Claude Code makes the lead's pane about a third of the window each time it starts a teammate (test run 3). A wider lead needs a tmux hook that sets the layout two seconds later; the command prints that hook and does not install it. The hook is set for the whole tmux server, so once installed it changes every split of every tmux session there.

Before it starts anything, the command checks the folder (PRD-R). A lead has one checkout, and a teammate cannot be placed in another folder, so a lead started in the wrong folder cannot be moved later. A folder that only holds checkouts, such as `<repo>-worktrees`, is none itself: the command lists the checkouts in it, each with its feature and whether it is ready, and asks for a number; with nothing typed it stops. The chosen checkout, or the folder given, must be the top folder of a git checkout and must have three things. A feature context: its own `CLAUDE.local.md` names one feature. A feature: that name has a record. A spec: the feature's folder below `docs/features/` holds a PRD, a design, an implementation plan and a test plan, the documents a lead cuts its tasks and checks from. When one is missing the command stops and names each missing thing; `--print` checks the same and starts nothing.

### DSGN-I — How a worktree lead works

The skill `worktree-lead` gives the lead its rules. They cover PRD-H, PRD-J and PRD-K.

- Before anything else it runs `coworker lead start --print --no-panes` in its folder. When the command stops, the lead cuts no task and starts no teammate: it passes on the list of checkouts or what the checkout lacks, and waits (PRD-R).
- It reads the feature's implementation plan and makes one task per unit of work that can be done alone.
- Each task names the files it may change. Two tasks that change the same file are ordered, and the later one waits.
- Each teammate is named after its task, so that "the session that did task C" can be found later.
- A teammate commits only its own files, adding each by path.
- The lead does not do a teammate's task itself while that teammate works.
- When every task is finished the lead runs the full tests and checks. Work that fails goes back to a teammate with the failure.
- Questions that do not block are collected in one list and asked at the end. A blocking question is asked at once.
- Before the lead exits it has every teammate write a few lines of handoff, then shuts them down.

Which list of tasks the teammates take from, the team's task list or the tracker, is QUES-D.

### DSGN-J — Telling a new session about its peers

The hook that already runs when a session starts gives its session id to `coworker feature facts --session`, and the facts gain one part: the other sessions that run now in the same checkout, each with its name, its team and what it was last asked. With none, it adds nothing. The hook asks for the facts only in a checkout that is in the project catalog and has an active feature, so a session elsewhere is not told. It covers PRD-M.

### DSGN-K — After a lead ends

A lead that exits normally stops its teammates first; Claude Code asks before it does (test run 1). A lead that crashes leaves its teammates running, and a resumed lead cannot reach them (test run 1). In both cases the roster still names every member. A new lead starts new teammates for the tasks that are not finished and gives each the id of the session that worked on the task before, so that it can read that session's handoff. The owner may instead reopen an old teammate with DSGN-F; it then continues as a session on its own, outside any team. This covers the second half of PRD-N. Which of the two is the default is QUES-E.

### DSGN-L — What the Live page needs

The behavior of the page belongs to the analytics-dashboard design; this clause states what this feature adds to it. Each session's data gains its team, its name in the team, whether it leads, and the task it has taken: the task of the team's task list that names the teammate as owner and is in progress, read from Claude Code's task files in `~/.claude/tasks/<team>/`. The page groups cards by project and then by checkout, keeps a team's cards together with the lead first, and shows for each feature which of its documents exist and which are final, read from the `state` line at the top of each document. This covers PRD-O, PRD-P and PRD-Q. Two small additions come from the comparison with other tools (`../raw/research/2026-12-25-ade-ui-comparison.md`): the browser tab's title starts with the number of sessions that wait. As built, each session's data also names its checkout (the top folder of its repository) and the state of each document of its feature, and a lead's mark counts the teammates that run now. Cards keep the order analytics-dashboard ARD-CT gave them, A to Z by name, so that a card does not move when its state changes; a team stands as one block, its lead first, where the first of its cards would stand. Putting waiting sessions first was built and taken out again, because it overturns that decision. Where these requirements are finally written is QUES-F.

## Testing Decisions

Three kinds of test are used, and the [test plan](../test-plan/walter-worker-swarm-test-plan.md) says which case uses which.

- **Automated, no Claude.** The brief, the recent-first rule, the roster columns and the page's grouping are tested with prepared data: a catalog, a few git repositories made in a temporary folder, and a small database.
- **Field test.** Behavior of Claude Code itself (teammates in panes, messages between folders, the task list, resuming) is tested by starting real sessions in a tmux server of their own, as the test runs did. It costs tokens and is run by hand before a release of this feature, not on every commit.
- **By hand.** What the owner sees in a real terminal.

How each success metric is verified is QUES-G.

## Out of Scope

Out of scope is listed in the [PRD](../prd/walter-worker-swarm-prd.md#out-of-scope).

## Further Notes

Instruction files in Claude Code's own temporary folder are not loaded (test run 3), so a field test must use an ordinary folder. Test sessions land in the analytics database like any other; a field test names its sessions with a prefix so that they can be told apart and removed. The setting `projects_root` is read from `~/.coworker/coworker.yaml` today; pull request 144 of walter-worker moves every setting into one file, and this one moves with them when that is merged.

## Alternatives Considered

- **A third-party orchestrator** such as those surveyed in `../raw/research/2026-12-16-swarm-landscape-and-value.md`. Rejected by ARD-A: the vendor's own features are replacing them.
- **One team under the tech lead for everything.** Rejected by ARD-G: a teammate cannot work in another folder.
- **Independent named sessions only, no agent teams.** They survive a lead and can be resumed, but have no shared task list and no automatic report. The owner chose agent teams inside a checkout (ARD-F); independent sessions remain the way back in DSGN-K.
- **A registry file that sessions write themselves.** Rejected: Claude Code already writes the team and the name into each transcript, and a file that sessions must remember to write goes stale.

## Drawbacks

- Agent teams are experimental. Their switches and behavior may change with a Claude Code release.
- A team does not survive its lead, so a long piece of work depends on the handoff lines of DSGN-I.
- Several sessions in one folder can still collide when a task's list of files is wrong.
- Every teammate costs tokens of its own, and each loads all instruction files and tools.
- The recent-first search picks by date after one fetch by relevance, so a weak note of this week is shown before a strong note of last month. This is the owner's rule (ARD-J); how strong a note must be is part of QUES-B.
- The team marks on the Live page come from the database, which is filled when a session's reply is imported. A teammate in its first long turn shows without its mark.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A Claude Code update changes agent teams | The field test is run before each release of this feature. Four places depend on Claude Code's formats: the switches in the start command, the team and name on transcript lines, the shape of a team's name, and the task files under `~/.claude/tasks/` |
| A message from the tech lead makes a session do something the owner did not want | The rules of DSGN-E; the receiving session's own permission checks still apply |
| Started outside tmux in the mode `tmux`, Claude Code starts a second copy of the tmux program, called a server, for the teammates, and the owner's tmux start-up script then reopens every saved tmux session inside it | The start command uses the mode `auto`, which runs teammates inside the lead instead (<https://code.claude.com/docs/en/agent-teams.md>), and the owner's script now does nothing in any server but the everyday one (ARD-I) |
| The roster misses a teammate whose transcript was not imported yet | The session still shows on the page and in the brief, without its team mark, until its first reply is imported; a lead whose own row is missing is found among the running sessions by the team's name |
| Test sessions fill the database | The name prefix of Further Notes |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | Does this feature stay at the top level in one piece, or become a sub-feature of walter-worker, or split into four? | Written at the top level in one piece, grouped so that it can be split | Owner | no |
| QUES-B | Is the window 7 or 10 days, and how does it widen? | 10 days, then 30, then all; "nothing found" means no result | Owner | no |
| QUES-C | What is the tech-lead folder called, where is it, and what is in it? | `<projects_root>/tech-lead`, holding only a `README.md` | Owner | no |
| QUES-D | Do teammates take tasks from the team's task list or from the tracker? | The team's task list during the work; the tracker records what is finished | Owner | no |
| QUES-E | After a lead ends, are old teammates reopened or replaced by default? | Replaced, with the old session's id handed over | Owner | no |
| QUES-F | Are the Live page requirements written here or in the analytics-dashboard PRD? | Here for now | Owner | no |
| QUES-G | How is each success metric verified? | The three kinds in Testing Decisions | Owner | no |
| QUES-I | Is the first version cut right: everything of IMPL-A to IMPL-I, while reopening sessions from the page and a terminal version wait? | Yes; this cut is the author's proposal of 2026-12-25 (ARD-K), not yet confirmed | Owner | no |
| QUES-H | Is a terminal version of the Live page built? | Only a mock exists, `../raw/mockups/2026-12-25-terminal-live-mock.txt`. The comparison recommends no full terminal version and a thin tmux layer instead (a waiting count in the status bar, a pop-up list that jumps to a pane) | Owner | no |

QUES-A to QUES-G each have a brief in the feature's map in the tracker (cicidi/agent-job-tracker#103 to #109), where it is talked through; QUES-H and QUES-I have none yet. None blocks the first version, because each has a default that can be changed later.

## Reversibility

Everything here can be taken out without loss. `coworker lead brief` and `coworker lead reopen` read and print. `coworker lead start` starts Claude Code and changes no file. The skills can be removed. Agent teams are switched on per session by the start command, so not using the command turns them off. Three things are changed outside the repository: the tech-lead folder with its `CLAUDE.local.md` (delete the folder), three empty-by-default columns in the analytics database under `~/.coworker/` (they can stay), and the guard line in the owner's tmux restore script, whose backup is beside it.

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
| Whether a message from the tech lead is held for approval by the receiving session | AI 查 | Delivered in run 3. The rule is on the official page: delivered, held or refused, by the receiver's `crossSessionInbound` setting or else by both sessions' permission modes (<https://code.claude.com/docs/en/cross-session-messaging.md>); see DSGN-E |
| Split and placement, window, folder, task source, recovery, page, verification, terminal version | 人决定 | QUES-A to QUES-I |

## Glossary

| Term | Meaning |
|---|---|
| Agent team | An experimental Claude Code feature: one session starts others, messages them and shares a task list with them |
| Analytics database | The SQLite file `~/.coworker/analytics/analytics.db` in which walter-worker keeps one row per session, with its messages and tool calls |
| Brief | What `coworker lead brief` prints: projects, checkouts, features and sessions |
| Checkout | One folder holding a working copy of a repository on one branch; git calls an extra one a worktree. One checkout holds one feature |
| Feature | A named piece of work in walter-worker, with its own spec documents |
| Handoff | A few lines a session writes before it stops: what it did, what is left, what it learned |
| Hook | A script Claude Code runs at a fixed moment, such as when a session starts or a reply ends |
| Importer | The part of walter-worker that reads each session's transcript into the analytics database |
| Lead | The session that starts a team. "Worktree lead" is the lead of a checkout's team |
| Live page | The dashboard page that shows the sessions running now, one card each |
| Pane | One terminal inside a tmux window |
| Project catalog | walter-worker's list of the owner's projects and their folders |
| Roster | The record of which session belonged to which checkout, feature and team |
| Skill | A file of instructions Claude Code loads when a task fits its description |
| Teammate | A session started by a lead as a member of its team |
| Teammate mode | The Claude Code option that says where teammates run: `auto`, `tmux` or `in-process` |
| Tech lead | A session that knows all projects and instructs other sessions; it leads no team |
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
