---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker Swarm — Design: the record of asked models

This is a part of the [design](walter-worker-swarm-design.md). It says how the [PRD part on the record](../prd/walter-worker-swarm-prd-call-record.md) is met; the words call, caller, record, labels and card are explained there. It builds on `ww ask` ([DSGN-R to DSGN-AB](walter-worker-swarm-design-asking-models.md)). Open questions stand in the [design's table](walter-worker-swarm-design.md#open-questions), QUES-AD to QUES-AG.

What is said about the code was read at commit `9a14b2d1`. **Tried** means that it was tried on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5 and a stand-in for the models' service; what matters of it stands in DSGN-AD and DSGN-AE. The review of the first version and the answers to it are in `../raw/review/2026-12-28-fable-277/`, which git ignores; what was decided from it is ARD-BB.

## Problem Statement

`ww ask` writes `facts.json` at the start and at the end of a call, in the folder that the caller names. That is not enough for a card, for four reasons. The dashboard does not know the folder. The file does not say which session asked. While the call runs, a seat that has its answer already looks like one that still works, because the file is not written again until the last seat ends. And a call of which no seat passes the check makes no folder at all, so "switched off" is seen nowhere.

The hooks, which record everything else about a session, cannot help. They see the command that starts the call and not what becomes of its seats, and they do not record sessions of OpenCode.

## Solution

`ww ask` writes a small file of its own for each call into one folder of walter-worker, beside the call and never in its way, and replaces it when a seat ends. The dashboard reads these files. The importer copies them into the analytics database and removes them later. Two commands add to the database what came of an answer and print all of it.

## Design

### DSGN-AC — The record file

One call is one JSON file, `~/.ww/analytics/asks/<call id>.json`. The id is the time in UTC and six random hexadecimal characters, so names sort by time and a reader can leave out old files without opening them. The folder can be read only by the user (mode 0700), also when it was there already and open to others, and so can the files (0600).

| Field | Type | Meaning |
|---|---|---|
| `call` | text | The id, as in the file's name and in `facts.json` |
| `agent`, `session` | text or null | The caller's tool and session id (DSGN-AD); both null without a caller |
| `role`, `team`, `about` | text or null | The labels |
| `characters` | number | The size of the text as it was sent, after keys were replaced |
| `started` | time in UTC | When the check had ended |
| `seats` | list | One object for each seat, in the order of the command line |

A seat has `seat`, `tool`, `provider`, `model_asked`, `model_answered`, `level`, `state` (`running`, `done`, `failed`), `reason`, `ended`, `found`, `seconds`, `tokens_in` and `tokens_out`. `found` is written only by the import (DSGN-AE). What `facts.json` calls "unknown" is null here. Readers ignore fields that they do not know.

The whole record is written each time: when the check has ended and the folder for the answers is taken, or no seat is good; when a seat ends; and when the call is ended from outside. It is written in a draft beside it, whose name begins with a dot, and put in its place in one step. A draft whose writing failed is removed, and readers skip names with a dot. A call that Codex's sandbox stopped writes nothing.

The reason is one of the phrases of PRD-BH. The places in the code that refuse or fail a seat know which of them applies, so they say it beside the sentence, as a second value of the refusal or the failure. Nothing is guessed from the sentence. A failure without such a value is `no complete answer`, and in the check `not ready`. So the sentence of a service never reaches the record. The name of the model that answered and the tokens do come from the service, and are cleaned as PRD-BE says before they are kept; most of that is done for `facts.json` already. This implements PRD-BD, PRD-BE and PRD-BH.

`facts.json` gets the field `call`. The labels are cleaned as PRD-BD says; none of them can end the call.

### DSGN-AD — The caller

`ww ask` reads the session from its environment, where the tools put it. The first tool in this table that left a mark is the caller's. Its id is taken from the second column, and when that is missing there is no caller; the next row is not tried then.

| Tool | The id | A mark is one of | A command of a started agent has |
|---|---|---|---|
| Codex | `CODEX_SESSION_ID`, else `CODEX_THREAD_ID` | These two and `CODEX_TOOL_CALL_ID` | The main session's id in the first and its own in the second (tried) |
| OpenCode | `WW_OPENCODE_SESSION`, which walter-worker's plugin sets | This one, `OPENCODE_PID`, and `OPENCODE` with the value 1 | The main session's id, because the plugin looks it up (tried) |
| Claude Code | `CLAUDE_CODE_SESSION_ID` | The same | The main session's id (seen in a real session) |

What the trial of 2026-12-28 saw in the environment of a command:

| Tool | Command of | Seen |
|---|---|---|
| Codex 0.180.0, `codex exec` | The main session | `CODEX_SESSION_ID` and `CODEX_THREAD_ID` with the same id, `CODEX_TOOL_CALL_ID`, `CODEX_VERSION` |
| Codex 0.180.0 | An agent it started | `CODEX_SESSION_ID` with the main session's id, `CODEX_THREAD_ID` with its own |
| OpenCode 1.19.5, `opencode run` | The main session | `OPENCODE=1`, `OPENCODE_PID`, `AGENT=1`, and no session id |
| OpenCode 1.19.5 | An agent it started | The same |
| Claude Code 2.1.349, a real session | A subagent | `CLAUDE_CODE_SESSION_ID` with the main session's id, and `CLAUDE_PID`, the main session's process |

OpenCode's plugins are asked for the environment of each command by the hook `shell.env`, which names the session; what a plugin adds arrives in the command (tried). For an agent the hook names the agent's own session, so the plugin uses its function that finds the topmost one. That function exists for the hooks already (walter-worker design, DSGN-N) and remembers what it found, so a session is looked up once. When it finds none within its time limit, the plugin sets nothing, and the call has no caller. It sets nothing either while walter-worker is off in OpenCode (walter-worker design, DSGN-N), and in a terminal that the user opens, for which OpenCode names no session. When the plugin sets nothing, a `WW_OPENCODE_SESSION` that OpenCode itself inherited is passed on to the command unchanged, because OpenCode starts a command with its own environment and adds what the plugins give.

Tried on 2027-01-02 with OpenCode 1.19.5, `opencode run`, a stand-in service and a home folder of its own, twice with the plugin and once without: with it, the records of a command of the main session and of a command of an agent that it started both named OpenCode and the main session's id; without it, both had no caller. The hook added 0.16 and 0.36 ms to the first command of the main session and 0.08 and 0.09 ms to the first one of the agent. It costs so little because the hook before each tool call has looked the session up already; the same lookup without what is remembered took 41 ms for the main session and 5 ms for the agent. A later command of a session goes the same way, through what is remembered; it was not timed apart.

Codex stands first because `ww task` has the same order for the same reason: a Codex that Claude Code started has the names of both (`me()` in `src/ww/tasks.py`). Who is nearer in the chain of processes is not looked up (ARD-BB).

When `CLAUDE_PID` is set and no process has that number, the id of Claude Code counts as missing. In the same way the marks of OpenCode do not count when `OPENCODE_PID` is set and no process has that number; then the next row is tried. This is one question to the system and starts no program. A value is used when it holds only letters, digits, `-` and `_` and at most 80 of them; otherwise it counts as missing.

Not tried: the interactive Codex (IMPL-AV does), a Codex older than 0.180.0, the OpenCode with its screen, and what a hook of Claude Code has in its environment. This implements PRD-BF.

### DSGN-AE — When recording fails

**Beside the call.** One thread of the call does everything that belongs to the record: finding the caller, cleaning, the lock below, and writing. The call only hands it a copy of the state and goes on. The thread catches every error, of whatever kind. Each later end of a seat tries again with the whole record, so a short trouble leaves no gap. When the last writing failed, or still goes on after the last second, the call says so at its end, in one line on the error output. The thread does not keep the program alive: at the end the command waits for it for one second at most. Starting the thread and handing over are guarded in the same way. A signal that ends the call is none of these errors and works as before. One that comes while the command waits in that last second ends the waiting; the exit code stays.

This is needed because the ends of the seats are taken in one loop of the main thread. An error that left this loop would stop all seats that still run. A model's name with half a character pair raises such an error, which is none of the operating system (tried).

**The lock.** For as long as it lives, a call holds the system's lock (`flock`) on an empty file beside its record, `<call id>.lock`. It takes the lock before the first writing and removes the file after the last one. Right after that it opens the file a second time and asks again. When it gets the lock twice, the lock holds nothing on this file system. When it cannot have the lock, or has it twice, the call is not recorded, and that is said like any other error of the record. The open file belongs to the call and not to the thread, so an end of the thread does not free the lock. The system gives a lock back when its holder ends, for whatever reason, and the started tools do not inherit it, because Python does not hand open files to a started program.

A record with a running seat was **broken off** when nobody holds its lock or the file is gone. Something else than a plain file in its place, such as a folder, a pipe or a link, counts as a file that is gone, and nothing is opened through a link. The reader then reads the record once more, because the call may have written its end in the meantime. If a seat is still running, it is broken off.

- Tried on Linux on 2026-12-28, 20 times: the lock was held while the call ran and free right after KILL, while three started programs still ran. A look at the lock took about a thousandth of a millisecond.
- macOS has the same call with the same rule. It was not tried there: no Mac was at hand when IMPL-AP was built.
- The number of a process is not used, so neither a new process with an old number nor a corrected clock can mislead a reader, and `ps` is not started.

**Who writes.** Only the call and the import write a record. The page, the terminal and the command show a broken-off seat without writing. They look with a shared lock, which two readers can have at once. The import takes the lock for itself, reads the record again, and writes `failed`, `broken off` and `found`, the present time. When it does not get the lock, it leaves the record to the next import. The call has the lock before its record can be seen, so a reader never stands in its way.

One bad file costs only itself, in the dashboard, the import and the commands. Only plain files are looked at, whose name holds a real date. A record counts as a whole or not at all: its numbers are whole, not negative, and not larger than the database can hold, its times are times, and everything else is text, which is cleaned when it is read. This implements PRD-BI and the last part of PRD-BH.

### DSGN-AF — The table and the import

The database gets one table, `asks`, with one row for each asked seat. Its key is `call` and `seat`. It has the fields of DSGN-AC, and three more that only DSGN-AH writes: `points`, `accepted` (numbers) and `chosen` (yes or no), all empty at first. It has indexes on `session` and `started`. `session` does not refer to the table `sessions`, because a call is often imported before its session is; `session_relations` leaves the reference out for the same reason (web-dashboard, DSGN-EF).

One function takes in all record files. It is called by the import after a reply, by the import of all sessions, and at the end of a session, so it needs no job of its own. For each file it first closes what was broken off (DSGN-AE) and then stores the seats. A row is brought up to date only while it is `running`, so an import that read an older state cannot undo a newer one. A row that says `running` and has no file any more becomes `broken off`, with the present time as `found`. Whether the file is there is asked for this one row at that moment, not taken from the list made at the beginning; a call that began in between has a row and is not on the list. The three added values are never touched.

It removes the file of a call that began more than 48 hours ago when all its seats have ended and are stored, and with it the lock file. A draft, a lock file without a record, and a record that cannot be read go when their name is older than 48 hours. This is the time that the Live page looks back (`RECENT_S` in `live.py`), so a file is there as long as a card can need it.

`ww analytics repair` builds sessions again from their transcripts and deletes rows of sessions that never were. It does not touch `asks`, because no transcript could bring the rows back. This implements PRD-BJ.

### DSGN-AG — The lines on the card

The function that gives the dashboard its sessions, `live_sessions`, adds `asks` to each session: what its card says folded and open. Each of the two has the seats with a line of their own (`own`) and the text of the last line (`last`). A seat has `tool`, `model`, `role`, `state`, `reason`, `started` and `seconds`. So a card gets at most 15 seats, however many its session asked. All of it comes from the files alone. A file whose name is older than 48 hours is skipped without a look at it; the import alone cares for it. A file is read again only when its number in the file system (inode), its time or its size changed. Time and size alone are not enough, because two writings can follow each other within one step of the clock. The hook that runs at every message asks for the short form of the sessions (`quick`), which leaves `asks` out.

A broken-off seat that no import has closed yet has no `found`. The page takes the moment at which it first saw it so, and keeps that in its memory. After a restart of the dashboard the hour of PRD-BG begins again, until an import has written the time.

Which seats get a line, their order, and the numbers of the last line are found in one place for both surfaces, `card` in `src/ww/asks.py`. How a state is written and what is cut first stands once for the terminal and once for the page, as for the other lines of a card. The label `about` is not among the fields, so it cannot be shown by mistake. All texts are cleaned like the other texts of a card (terminal-dashboard DSGN-ED).

- **Place.** The lines are part of line 5 of the order on a card (ui DSGN-G): after what the session does now, before the status block. In the terminal the keys of a question stand below the whole text of the card, so there each line above them pushes them down. This is why a waiting folded card has one line.
- **Clock.** The page and the terminal redraw a card only when something on it changed. A running time would change each second, so it is moved like the clock of the state and does not count as a change. In the terminal the lines are a part of the card of their own for this.
- **Color.** Running, done and failed take the colors that the states "working", "ready" and an error have in `src/ww/look.py`. No color is added.
- **Samples.** The sample page of the web (`/dashboard/#/look`) and `ww dashboard look` get one session with one asked model and one that waits with four, one of them failed.

No other part of the dashboard uses `asks`. An asked model makes no card: the calls of Claude Code run in a folder that the Live page leaves out (`_own_call` in `live.py`), and those of Codex and OpenCode run without the hooks and the plugin that would write a session down. The Live page for OpenCode (cicidi/walter-worker#273, R4) must keep it so. This implements PRD-BG.

### DSGN-AH — Adding and reading

`ww session asked` and `ww session asked-note` (PRD-BL, PRD-BK) stand beside `ww session relate`, which also says something about stored sessions. Both take in the record files first. They work on the database and wait for it like every other command; only `ww ask` must not. Exit codes: 0; 1 when the database cannot be read or written; 2 for a refusal.

Both write, so neither works where walter-worker's folder may not be written, as in Codex's sandbox (PRD-BK).

The commands are thin. Behind them stand two functions that a program calls: one gives the rows of a session or all rows, as in `--json`; the other sets `points`, `accepted` and `chosen` for a call and a seat and raises a refusal with its reason.

#### What `model-team` will use

cicidi/walter-worker#279 needs four things of this record, and each follows from the clauses above. Nothing else is built for it now.

| Need of #279 | What is there |
|---|---|
| Role, team and subject go into the record | The three labels, as arguments of the function behind `ww ask` too |
| Its commands add what came of a run | The function behind `ww session asked-note` |
| Several calls belong to one run | Each call gives back its id, and `facts.json` has it. #279 keeps the ids in the folder of its run |
| It must know the calling tool, to compare it with the team's main model | The function of DSGN-AD |

A field for the run itself is not added, because #279 has not said yet what a run is called. A later field breaks no reader.

## Out of Scope

As in the [PRD](../prd/walter-worker-swarm-prd-call-record.md#out-of-scope).

## Alternatives Considered

- **The dashboard reads `facts.json`**, and the record only names its folder. Rejected: the caller may delete the folder, a call without a good seat has none, and the file would have to be written at each seat's end anyway.
- **A record in the folder of the session**, `~/.ww/analytics/sessions/<id>/`, as the issue proposed. Rejected: sessions of OpenCode and calls without a session have no such folder, the dashboard would have to look into the folder of each session, and that folder is deleted by rules for something else.
- **`ww ask` writes into the database.** Rejected: opening it can wait up to 5 seconds for a lock (`WAL_PATIENCE` in `db.py`), and a broken database would stand in the way of a call.
- **The hooks write the record.** Rejected: see the Problem Statement.
- **The full sentence of a failure in the record.** Rejected: a service can repeat a piece of the text in it.
- **The chain of parent processes decides which tool called.** Rejected: it needs `ps`, shows another name for a tool that is a script, says nothing for a command that runs on by itself, and was not tried on macOS; no requirement needs it.
- **The number of the process and its start tell whether a call still runs**, as for sessions. Rejected: a corrected clock misleads it, and between the reader's look and its writing the call can end; a lock has neither fault.
- **A record that is written in the call itself.** Rejected: a disk that hangs would hold the call.
- **Added values in the record file.** Rejected: the file is removed after two days, and a value can come later.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A tool renames its variable, and calls lose their session | The call is recorded without a caller and is printed by the command. The script that tries the tools before a release checks the variables |
| A terminal inherits the variable of a session that started it, for example through a tmux server, and a person's call lands on that session's card | When the session's process has ended, the id does not count. While it runs, this is accepted: the call is true and only stands in the wrong place, there and in the database |
| The page becomes slow with many calls | Files are read again only when they changed, and are removed after two days when imports run. When none runs, old names are skipped without a look at the files: 10000 names took 1.6 milliseconds in the review's trial |
| A home folder on a network does not know the lock, or gives it to everybody | The call says that it is not recorded, and goes on (DSGN-AE) |
| A terminal inherits the marks of a Codex that has ended, and a session of Claude Code there loses its calls to it | Accepted: Codex names no process. The calls are recorded and printed, with the wrong session |
| The person who reads a killed call as failed does not know that the tool still runs and costs money | PRD-BH says it; `ww ask` ends its tools in every case but KILL |
| Someone reads the table as a score of the models | Only facts are stored, with the role beside them. The dashboard has no page for it |
| The caller writes something private into `--about` | At most 200 characters, keys are taken out, it is never shown on the dashboard, and the help text says that it is kept (QUES-AE) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: DSGN-AC to DSGN-AH (cicidi/walter-worker#277) |
| 0.2.0 | 2026-12-28 | After the review by Fable (ARD-BB): a thread of its own for the record, a lock in place of the process's number, a fixed order of the tools, only the import closes a broken-off call, the size of the text, what the trial saw |
| 0.3.0 | 2026-12-28 | After the second look by Fable (ARD-BC): the lock is tried twice and belongs to the call; a running row asks for its file at that moment; `OPENCODE_PID`; a signal in the last second |
| 0.4.0 | 2026-12-28 | DSGN-AE as built: the trouble of the record is said at the end of the call, and only when the last writing failed; the lock was not tried on macOS |
| 0.5.0 | 2026-12-28 | DSGN-AG as built: the lines are a part of their own in the terminal |
| 0.6.0 | 2026-12-28 | After the review of the code: DSGN-AC, DSGN-AE: a bad file costs only itself, the mode of a folder that was there; DSGN-AG: a card gets only the lines it shows |
| 0.7.0 | 2027-01-02 | DSGN-AD: the plugin of OpenCode as built and tried, with the time it adds; DSGN-AE: something else than a plain file in place of the lock counts as gone |
