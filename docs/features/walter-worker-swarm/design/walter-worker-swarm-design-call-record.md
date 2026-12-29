---
feature: walter-worker-swarm
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Design: the record of asked models

This is a part of the [design](walter-worker-swarm-design.md). It says how the [PRD part on the record](../prd/walter-worker-swarm-prd-call-record.md) is met; the words call, caller, record, labels and card are explained there. It builds on `ww ask` ([DSGN-R to DSGN-AB](walter-worker-swarm-design-asking-models.md)). Open questions stand in the [design's table](walter-worker-swarm-design.md#open-questions), QUES-AD to QUES-AG.

What is said about the code was read at commit `9a14b2d1`. **Tried** means that it was tried on 2026-12-28 with Claude Code 2.1.349, Codex 0.180.0 and OpenCode 1.19.5 and a stand-in for the models' service; the record is `../raw/research/2026-12-28-session-ids-trial.md`.

## Problem Statement

`ww ask` writes `facts.json` at the start and at the end of a call, in the folder that the caller names. That is not enough for a card, for four reasons. The dashboard does not know the folder. The file does not say which session asked. While the call runs, a seat that has its answer already looks like one that still works, because the file is not written again until the last seat ends. And a call of which no seat passes the check makes no folder at all, so "switched off" is seen nowhere.

The hooks, which record everything else about a session, cannot help. They see the command that starts the call and not what becomes of its seats, and they do not record sessions of OpenCode.

## Solution

`ww ask` writes a small file of its own for each call into one folder of walter-worker, and replaces it when a seat ends. The dashboard reads these files. The importer copies them into the analytics database and removes them later. Two commands add to the database what came of an answer and print all of it.

## Design

### DSGN-AC — The record file

One call is one JSON file, `~/.ww/analytics/asks/<call id>.json`. The id is the time in UTC and six random hexadecimal characters, so names sort by time and a reader can leave out old files without opening them. The folder can be read only by the user (mode 0700), and so can the files (0600).

| Field | Type | Meaning |
|---|---|---|
| `call` | text | The id, as in the file's name and in `facts.json` |
| `agent`, `session` | text or null | The caller's tool and session id (DSGN-AD); both null without a caller |
| `role`, `team`, `about` | text or null | The labels |
| `started` | time in UTC | When the check had ended |
| `pid` | number | The process of `ww ask` |
| `seats` | list | One object for each seat, in the order of the command line |

A seat has `seat`, `tool`, `provider`, `model_asked`, `model_answered`, `level`, `state` (`running`, `done`, `failed`), `reason`, `ended`, `seconds`, `tokens_in` and `tokens_out`. What `facts.json` calls "unknown" is null here. Readers ignore fields that they do not know.

The file is written in a draft beside it and put in its place in one step. It is written at three moments: when the check has ended and the folder for the answers is taken, or no seat is good; each time a seat ends; and when the call is ended from outside. `ww ask` already gets the end of each seat in one thread, one after the other, so the writings need no lock. The first one comes before any text is sent. A call that Codex's sandbox stopped writes nothing.

The reason is one of the words of PRD-BH. The places in the code that refuse or fail a seat know which of them applies, so they say it beside the sentence, as a second value of the refusal or the failure. Nothing is guessed from the sentence. A failure without such a value is `no complete answer`, and in the check `not ready`. This keeps the words of a service, which can repeat the text, out of the record by construction. This implements PRD-BD, PRD-BE and PRD-BH.

`facts.json` gets the field `call`. The three labels are checked with the rest of the command line, before the seats are (PRD-BD). The rules for keys that the text goes through are applied to them.

### DSGN-AD — The caller

`ww ask` reads the session from its environment, where the tools put it:

| Tool | Variable | A command of a started agent has |
|---|---|---|
| Claude Code | `CLAUDE_CODE_SESSION_ID` | The main session's id (seen in a real session) |
| Codex | `CODEX_SESSION_ID`, and `CODEX_THREAD_ID` when that is missing | The main session's id in the first and its own in the second (tried) |
| OpenCode | `WW_OPENCODE_SESSION`, which walter-worker's plugin sets | The main session's id, because the plugin looks it up |

OpenCode itself gives a command no session id (tried). Its plugins are asked for the environment of each command by the hook `shell.env`, which names the session; what a plugin adds arrives in the command (tried). For an agent the hook names the agent's own session, so the plugin uses its function that finds the topmost one. That function already exists for the hooks (walter-worker design, DSGN-N). When it finds none within its time limit, the plugin sets nothing, and the call has no caller.

A value is used when it holds only letters, digits, `-` and `_` and at most 80 of them. Otherwise it counts as missing.

When the names of more than one tool are there, the chain of parent processes decides: the first one that is called `claude`, `codex` or `opencode`, or whose number is in `CLAUDE_PID`, is the caller's tool. The three names were seen in the trial. One `ps` gives the chain; it took 0.02 seconds and gets at most one second. When it does not decide, the order is Codex, OpenCode, Claude Code. `ww task` puts Codex before Claude Code too (`me()` in `src/ww/tasks.py`), and walter-worker itself starts no session of Claude Code from the others that could run a command. With one name alone, `ps` is not started. This implements PRD-BF.

### DSGN-AE — When recording fails

Everything that belongs to the record is kept apart from the call: finding the caller, writing, and replacing. An error of the operating system in any of them is caught there. The first one is said once on the error output. Each later end of a seat tries again with the whole record, so a short trouble leaves no gap. No writing waits for a lock, forces the data to the disk, or opens the database.

The dashboard and the importer treat a file that they cannot read as absent, and leave it. This implements PRD-BI.

**Broken off.** A record with a running seat whose process is gone was broken off. The process counts as gone when no process has the number, or when the one that has it began more than 60 seconds after `started`; the same allowance for a corrected clock is used for sessions (`_running` in `src/ww/handoff.py`). The reader then reads the file once more, because the call may have written its end in the meantime. If a seat is still running, the reader writes `failed`, `broken off` and the present time into the file. The Live page closes the record of a killed session in the same way (`_close` in `live.py`). When `ps` gives nothing, the record stays as it is until the next reading. This implements the last part of PRD-BH.

### DSGN-AF — The table and the import

The database gets one table, `asks`, with one row for each asked seat. Its key is `call` and `seat`. It has the fields of DSGN-AC except `pid`, and three more that only DSGN-AH writes: `points`, `accepted` (numbers) and `chosen` (yes or no), all empty at first. It has indexes on `session` and `started`. `session` does not refer to the table `sessions`, because a call is often imported before its session is; `session_relations` leaves the reference out for the same reason (web-dashboard, DSGN-EF).

One function takes in all record files. It is called by the import after a reply, by the import of all sessions, and at the end of a session, so it needs no job of its own. A row that is there is brought up to date, and its three added values are not touched. A file is removed when its seats are stored, all of them have ended, and the last one ended more than 48 hours ago. This is the time that the Live page looks back (`RECENT_S` in `live.py`), so a file is there as long as a card can need it.

`ww analytics repair` builds sessions again from their transcripts and deletes rows of sessions that never were. It does not touch `asks`, because no transcript could bring the rows back. This implements PRD-BJ.

### DSGN-AG — The lines on the card

The function that gives the dashboard its sessions, `live_sessions`, adds a list `asks` to each session. An entry has `call`, `seat`, `tool`, `model`, `role`, `state`, `reason`, `started`, `ended` and `seconds`. It comes from the files alone. A name of a file that is older than 48 hours is not opened unless the file was changed since, and a file that has not changed is not read again. The hook that runs at every message asks for the short form of the sessions (`quick`), which leaves the list out.

Both surfaces get the entries in the order of PRD-BG. How many are shown, and the line with the rest in numbers, follow the same rule on both; the rule stands once in Python for the terminal and once in the page's script, as for the other lines of a card. The label `about` is not in the list, so it cannot be shown by mistake. All texts are cleaned like the other texts of a card (terminal-dashboard DSGN-ED).

- **Place.** The lines are part of line 5 of the order on a card (ui DSGN-G): after what the session does now, before the status block. In the terminal the keys of a question stand below the whole text of the card, so there each line above them pushes them down. This is why a waiting folded card has one line.
- **Clock.** The page and the terminal redraw a card only when something on it changed. A running time would change each second, so it is moved like the clock of the state and does not count as a change.
- **Color.** Running, done and failed take the colors that the states "working", "ready" and an error have in `src/ww/look.py`. No color is added.
- **Samples.** The sample page of the web (`/dashboard/#/look`) and `ww dashboard look` get one session with one asked model and one that waits with four, one of them failed.

No other part of the dashboard uses the list. An asked model makes no card: the calls of Claude Code run in a folder that the Live page leaves out (`_own_call` in `live.py`), and those of Codex and OpenCode run without the hooks and the plugin that would write a session down. The Live page for OpenCode (cicidi/walter-worker#273, R4) must keep it so. This implements PRD-BG.

### DSGN-AH — Adding and reading

`ww session asked` and `ww session asked-note` (PRD-BL, PRD-BK) stand beside `ww session relate`, which also says something about stored sessions. Both take in the record files first. They work on the database and wait for it like every other command; only `ww ask` must not. Exit codes: 0; 1 when the database cannot be read or written; 2 for a refusal.

The commands are thin. Behind them stand two functions that a program calls: one gives the rows of a session or of a number of days, as in `--json`; the other sets `points`, `accepted` and `chosen` for a call and a seat and raises a refusal with its reason.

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
- **Added values in the record file.** Rejected: the file is removed after two days, and a value can come later.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A tool renames its variable, and calls lose their session | The call is recorded without a caller and is printed by the command. The script that tries the tools before a release checks the variables |
| A terminal inherits the variable of a session that started it, for example through a tmux server, and a person's call lands on that session's card | Accepted: the line is true and only stands in the wrong place, and it goes after an hour |
| The page becomes slow with many calls | Files are read again only when they changed, and are removed after two days when imports run |
| Someone reads the table as a score of the models | Only facts are stored, with the role beside them. The dashboard has no page for it |
| The caller writes something private into `--about` | At most 200 characters, keys are taken out, it is never shown on the dashboard, and the help text says that it is kept (QUES-AE) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: DSGN-AC to DSGN-AH (cicidi/walter-worker#277) |
