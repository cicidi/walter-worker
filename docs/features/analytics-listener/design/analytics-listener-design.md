---
feature: analytics-listener
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Listener — Design

Requirements are in the [PRD](../prd/analytics-listener-prd.md). Decisions are in the [decision history](../decision-history/analytics-listener-decision-history.md). Behavior below was read from the code at commit `a0f4ce0`, and a `file:line` citation without a commit refers to it. Text updated for walter-worker PRs #22 and #23 cites `634adf1`. Files named without a folder are under `src/ww/analytics/hooks/`, `src/ww/analytics/`, or `src/ww/memory/`. Where the code does not meet a requirement, the gap is an Open Question.

## Problem Statement

walter-worker wants to answer questions such as "which tools do I use most", "how long do sessions last", and "what did I work on last week", and its [memory platform](../../memory-platform/design/memory-platform-design.md) wants the raw material of past sessions. Claude Code keeps transcripts, but not in a form that is easy to query across sessions, and it has no ready list of how long each tool ran or which files a session touched.

## Solution

Small shell hooks append one JSON line per event to plain files, which is cheap enough to run on every prompt and tool call and cannot corrupt a database if interrupted. Importers, run by the Stop hook after every reply, on demand, or by a background loop, turn those files and Claude Code's own transcripts into rows in one SQLite database, which every reader queries.

## User Stories

The user stories are in the [PRD](../prd/analytics-listener-prd.md#user-stories).

## Implementation Decisions

Hooks are bash scripts with small Python helpers for JSON parsing; the reason is UNKNOWN (ARD-B). Claude Code transcripts are the preferred source of message text, because they contain the assistant's replies, which the hooks never see (ARD-C). The database schema is created and migrated on every connection, so a missing or old database is never an error.

## Design

### DSGN-A — Hooks and the files they write

The installer copies the hook scripts to `~/.coworker/analytics/hooks/` and registers them in `~/.claude/settings.json` with no timeout set (`setup/install.sh:652-662` at `a0f4ce0`). Without a timeout of its own, a command hook gets Claude Code's default limit, which is 600 seconds according to the hooks reference read on 2026-11-24. SessionEnd hooks get far less (memory-platform DSGN-A) ([Claude Code hooks reference](https://docs.claude.com/en/docs/claude-code/hooks)).

| Hook | Claude Code event | Writes |
|---|---|---|
| `on-user-prompt.sh` | `UserPromptSubmit` (prompt submitted) | One line in `sessions/<id>/messages.jsonl` with the time, the type `user`, the sequence number, and the full prompt |
| `on-pre-tool.sh` | `PreToolUse` (before a tool runs) | One line in `sessions/<id>/tools.jsonl` with the phase `before`, the tool name, the call id, the sequence number, and the full tool input |
| `on-post-tool.sh` | `PostToolUse` (after a tool runs) | One line in `tools.jsonl` with the phase `after`, the tool name, the call id, the result, and the duration |
| `on-stop.sh` | `Stop` (the assistant finished a turn) | Sets or refreshes a `closed` time in `sessions/<id>/session.yaml`, runs `ww memory curate --if-due`, imports the transcript (`ww analytics import-session`, DSGN-C), and, after the first turn only, appends one line for the session to `~/.ww/analytics/index.jsonl` |
| `on-correction.py` | `UserPromptSubmit` (prompt submitted) | A draft trace, when the prompt reads as a correction (DSGN-D) |

All paths above are under `~/.ww/analytics/`. The first hook of a session creates `sessions/<id>/session.yaml` with the session id, creation time, the tool name `claude-code`, and the working folder. Sequence numbers come from a per-session counter file, `.seq`, which `record.py` reads and advances under a file lock (`record.py:42-56` at `634adf1`). The hooks write local times with a UTC offset. These rules implement PRD-A.

The after-record's result is Python's `str()` of the tool response, cut to 10,000 characters and then quoted as a JSON string (`record.py:34-40` at `634adf1`, ARD-F). A response that is a dictionary is therefore stored as Python text such as `{'a': 'b'}`, not as JSON (QUES-O).

Claude Code fires `Stop` each time the assistant finishes a turn, not only when the session ends ([Claude Code hooks reference](https://docs.claude.com/en/docs/claude-code/hooks)); the hook's own comment says so (`on-stop.sh:24`). Two things follow. The `closed` time is the time of the last finished turn, not a session end. The `index.jsonl` line is written once, after the first turn, so its message and tool counts describe the first turn and never change (`on-stop.sh:30-49`).

The same installer step registers `on-session-end.sh` on `SessionEnd`. That hook imports the chat once more (DSGN-C), then runs memory capture and close, and has the dashboard's summary written (analytics dashboard, DSGN-CY), once per session (`setup/install.sh:700` at `634adf1`). Apart from the import, the hook belongs to the [memory platform](../../memory-platform/design/memory-platform-design.md) feature (its DSGN-A and ARD-H), not to this one.

The hooks also keep one small file with the present state of each running session. It holds no text of a command (PRD-I). The command that the Live page shows for a permission prompt is read from the terminal and kept nowhere ([web-dashboard](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history-04-live-answers.md) ARD-DM).

### DSGN-B — Failure behavior

Claude Code treats a hook's exit status as follows: 0 is success, 2 blocks the event, and any other non-zero status is reported but does not block the session. For a `UserPromptSubmit` hook that exits 0, Claude Code adds what the hook prints on standard output to the model's context ([Claude Code hooks reference](https://docs.claude.com/en/docs/claude-code/hooks)). No hook here exits 2 on purpose.

Every write in the prompt and tool hooks ends in a step that ignores failure (`on-pre-tool.sh:8` and the same line in the other two at `634adf1`), so those hooks exit successfully even when the disk is full. This implements the "exits successfully" part of PRD-B for those hooks. Two exceptions break it today: the last write in `on-stop.sh` is not guarded (`on-stop.sh:56-57` at `634adf1`), and `on-correction.py` has no error handling around its file write (`on-correction.py:85-102`) (QUES-B). Since PR #23 the counter is advanced under a file lock, so two hooks firing together get different numbers (QUES-C).

Before PR #23, an exit status of 0 did not mean the record was valid. The tool hooks had Python print each payload field on its own line and read the fields back one line at a time (`on-pre-tool.sh:9-15`, `on-post-tool.sh:10-19`). A field that contains a newline, such as a tool call id, shifted every later field by one line, and the hook wrote a line that is not valid JSON. When the payload was not JSON at all, `read` cleared the default value, so `on-user-prompt.sh` wrote `"content":}` (`on-user-prompt.sh:13-21`). When `duration_ms` was `null`, `on-post-tool.sh` wrote the Python word `None` (`on-post-tool.sh:18`). The hook-file importer, which both `import` and `once` use, skips a line it cannot parse without any warning (`import_data.py:162,175`), so those records were lost silently. The 2026-11-24 review counted, read-only on the owner's machine, 1,596 of 8,171 before-records, 1,541 of 7,943 after-records, and 54 of 486 message lines that do not parse (`../raw/review/2026-11-24-spec-review-analytics-listener-gaps.md`). PR #23 builds each record with one `json.dumps` call (`record.py:53-54` at `634adf1`). These three cases now give valid lines, which answers QUES-J; lines written before the fix still do not parse.

Each shell hook starts two Python interpreters, not one: one in `common.sh:12` reads the session id, and `record.py` writes the record (at `634adf1`). `on-stop.sh` also runs `ww memory curate --if-due` synchronously on every turn (`on-stop.sh:28`). Since PR #22 it also imports the transcript inline after every reply, which its comment puts at about 0.4 s for a 30 MB transcript (`on-stop.sh:30-36` at `634adf1`). When the curator is not due, the curate command only reads a stamp file. When it is due, the stamp is written only after a run without errors (`cli_memory.py:462-484`). So while mem0 (the memory library, see Terms) is unavailable or a run keeps failing, every turn either loads the mem0 library, which happens before the API key is checked (`mem0_client.py:73`), or reruns the whole curator. Nothing bounds this below Claude Code's default hook limit (DSGN-A), so PRD-B's "finishes quickly" is not guaranteed (QUES-M).

With `HOME` unset, the shell hooks build their paths from an empty `$HOME`, so they try to write under `/.ww`, which an ordinary user cannot create. The prompt and tool hooks print errors on standard error and exit 0, and `on-stop.sh` exits 1 because its last write is unguarded. `on-correction.py` uses Python's `Path.home()`, which falls back to the home directory in the system's user database, so it still writes its trace into the real home directory. These results were observed by the 2026-11-24 review (`../raw/review/2026-11-24-spec-review-analytics-listener-gaps.md`, finding I5).

A prompt or tool record whose payload has no session id goes to `sessions/_unattributed/`, and those hooks write no `session.yaml` there (`common.sh:31-35`). The quarantine is not complete. When `on-stop.sh` gets no session id, it appends a `closed:` line to `_unattributed/session.yaml` and so creates that file (`on-stop.sh:13-19`), and it adds an `index.jsonl` line for the id `_unattributed`. The importers skip directory names that start with `_`, so these records never become a session (`run_once` in `auto_import.py`). This implements PRD-C; the file that `on-stop.sh` creates is QUES-L.

### DSGN-C — Import into the database

The database is `$WW_ANALYTICS_DB` if set, else `~/.ww/analytics/analytics.db`. Every connection creates the parent folder, turns on write-ahead logging and foreign keys, creates any missing table, and runs the migrations, including renaming the old `initiative` column to `feature`. SQLite does not wait for the lock when several processes turn on write-ahead logging in a new database at once, so that step is tried again for up to 5 seconds. This implements PRD-E. The main tables are `sessions`, `session_relations` (how two sessions relate, [web dashboard](../../ui/features/web-dashboard/design/web-dashboard-design-live-sessions.md), DSGN-EF), `messages`, `tool_calls`, `file_ops`, `session_stats`, `replies` (the tokens of each answer, with the model that gave it and the cost where the agent reports one; the cost of a Claude Code session is known only as a whole, from its status line, [analytics dashboard](../../ui/features/web-dashboard/design/web-dashboard-design-live-board.md), DSGN-CX), `skills`, `knowledge`, `session_summaries`, and `asks` (the models that sessions asked with `ww ask`, one row for each asked seat).

The `ww analytics` commands run the importers. Only `repair` takes an option.

One damaged line does not make a whole session fail to import. A line of a transcript that is not a JSON object is left out, and a byte or half an emoji that does not form a character is stored as a replacement sign; every other line is imported. The same holds for the records of the hooks and for the entries of `opencode.db`. An OpenCode session that still cannot be stored is left out as a whole, `once` names it, and the next import tries it again; the other sessions are stored.

The records of asked models, `~/.ww/analytics/asks/*.json`, are taken in by `once` and `import-session` at their end, and by the commands `ww session asked` and `ww session asked-note`. How is in [walter-worker-swarm](../../walter-worker-swarm/design/walter-worker-swarm-design-call-record.md), DSGN-AF. `repair` leaves the table as it is.

A session of OpenCode has no transcript and no Stop hook, so no hook imported it: until 2027-01-01 it reached the database only when somebody ran `once` by hand, and nothing starts `daemon`. Its plugin now starts `ww analytics import-session` with `{agent: opencode, session_id}` when a turn ends (`session.idle` of a session of the user's, `after-turn.ts`), detached as the summary is, and the command runs `import_opencode`, which reads every session that changed since the last import. Turns that end within ten seconds share one import; each import replaces the timer of the one before, and a timer that fires after its window was replaced does nothing, so a late timer cannot start an import inside a newer gap; one that is still owed when OpenCode quits is started by `dispose`. A failure while the import starts is caught, so it never leaves the plugin, and the next turn tries again at once. This implements PRD-V. `ww check` has the check `opencode data` for this: a session of the user's that is not stored, or changed after what is stored of it, and has not changed for two hours since has no import coming, and the line names `ww analytics once`. Found on a machine on 2027-01-01: nine sessions of two weeks were missing while the dashboard said 0 sessions for today.

The importers look for the files where the programs keep them: the transcripts under `CLAUDE_CONFIG_DIR` when it is set, and `opencode.db` under `XDG_DATA_HOME` when that is set. The paths below are the usual ones.

| Command | Behavior |
|---|---|
| `create-db` | Creates the database with its schema |
| `import` | The same pass as `once`, with a line for each session |
| `once` | One pass: Claude Code transcripts under `~/.claude/projects/`, then sessions of Codex (DSGN-G), then hook directories, then OpenCode sessions from `opencode.db`. A transcript or an OpenCode session is imported again when it changed after its last import; a hook directory is skipped when its session is in the database, has a transcript, or comes from OpenCode (`run_once` in `auto_import.py`) |
| `repair` | Reserves a fresh file beside the database and backs up to it with SQLite before repairing any rows. It then removes invented and duplicate rows and whatever a session copied from the session it continues ([web dashboard](../../ui/features/web-dashboard/design/web-dashboard-design-usage-pages.md), DSGN-CO), imports every source again, and fills the relations between sessions. `--db` names another database. |
| `daemon` | Runs `once` every 30 minutes, forever; nothing starts it automatically |
| `import-session` | Imports the one transcript named in a hook payload on standard input; quiet with exit 0 when there is none. The Stop hook runs it after every reply (`cli_analytics.py:49-73` at `634adf1`). With `agent: opencode` in the payload it names no transcript: every session of OpenCode that changed since the last import is read from `opencode.db` (below) |

Importing a hook session (the path used by `import`, and by `once` for hook directories) infers the project from the working folder, the git branch, and the active feature from the project's `CLAUDE.local.md` or the branch prefix. It takes message text from the matching Claude Code transcript when one exists, keeping the user's typed prompts and the assistant's text whole (ARD-F), and falls back to the hook's `messages.jsonl` otherwise. It pairs before and after tool records by call id and records which files Read, Write, Edit, and Glob touched. OpenCode (another AI coding tool, see Terms) sessions are read from `~/.local/share/opencode/opencode.db` with their messages, tool calls, results up to 2,000 characters, durations, tokens, and cost. The tool calls and tokens of a sub-agent count in the session that started it (`import_opencode` in `auto_import.py`).

For feature attribution, a recorded YAML feature comes first, followed by the Codex SessionStart snapshot (including an empty snapshot), then the value already stored for the session (including an unknown feature). The write checks for an existing attribution in the same SQL statement that replaces the row. Only a session with none of these records uses the checkout's active feature or branch prefix.

If the full hook import fails, the automatic importer rolls it back and writes minimal metadata only when the session is still absent. A session another importer saved in the meantime keeps its metadata and statistics.

When the next prompt comes, OpenCode deletes the messages and tool calls that `/undo` took back, so the next import takes them out of the database too. Their token use stays, because it was paid for (ARD-G). A hook session without a working folder gets no branch or feature inferred from the importer's working directory.

`repair` removes an OpenCode session that `opencode.db` does not have only when it has an agent (an unnamed hook session is matched the same way) and, when known, its start is within 120 seconds of a native session family whose root is stored in the analytics database, the project and working folder agree (an empty one is unknown, not a contradiction), and every tool call of the duplicate matches a call of that one native session family (a root with its sub-agents, which the importer stores as one) by callID, by a time within 5 seconds, and by the tool and arguments, which both sides must hold. The stored root must already hold the matched calls, so with OpenCode support off or a failed import the hook copy stays; a pass after the import removes it once the native rows are there. An empty argument object on the native side and no arguments on the hook side neither prove nor contradict while another call of the same session matches in full. One equal callID, a call with a missing tool or arguments, a call with an empty id, calls split across two native families, and equal messages are not enough, because no importer can bring the rows back (PRD-M, TST-Q). For an unnamed hook session its start, folder and project come from what the hook stored; an empty one is unknown, not a contradiction.

The transcript importer, which the Stop hook and `once` run, stores less. Since PR #22 it stores a typed prompt, which Claude Code stores as a plain string, and skips strings Claude Code added itself (`auto_import.py:36-47` at `634adf1`). Since 2026-12-14 it also stores a prompt the user sent while Claude was working: the transcript holds it as an attachment of the type `queued_command`, and only one with the origin `human` is the user's. Sessions imported before that get these prompts with `ww analytics repair` or their next reply. It takes the project from the working folder in the transcript, and from the encoded folder name only when there is none. Since 2026-12-14 it stores the session's name. It takes the time of the last line as the closed time and leaves the branch and feature empty. It stores the time from a tool call to its result as the call's duration (since 2026-12-14; a duration already stored stays). It stores a result only when the call failed or asked the memory (analytics-dashboard, DSGN-CW) (`auto_import.py:143-147,180-184`). Because `once` then skips the hook directory with the same id, the hook's tool results never arrive (QUES-D, QUES-K). Running `import` on that directory does not fill them in, because it adds only new tool calls; reproduced in a scratch database on 2026-11-24 (QUES-I). Every typed prompt now reaches the database at the next `Stop`, which meets the PRD's first success metric for prompts; tool results stay missing on this path (QUES-I). A last turn the user interrupts fires no `Stop`, so it is imported when a session ends (`catch_up`, below). Transcript times are UTC with a `Z` suffix, unlike the hooks' local times.

A sub-agent of Claude Code has a transcript of its own, in the folder `<session id>/subagents/` beside that of the session. Until 2026-12-14 nothing read them, although 450 of them, in 51 sessions, held 24,690 tool calls and 19.6 of the 32.6 million tokens that Claude Code wrote. The importer now counts their tool calls, tokens, files, and skills in the session that started them, as it does for OpenCode. `tool_calls.parent_call_id` holds the call that started the sub-agent (for OpenCode the id of its session), and `replies.agent_id` the sub-agent. What a sub-agent was told is not a prompt from the user and is not stored. Each call and reply takes the line number the session had reached at that time, so it belongs to the right turn. A sub-agent whose file did not change after the last import is not read again: the sub-agent files of one session take 913 MB. Whether they should count at all is QUES-CG of the [dashboard](../../ui/features/web-dashboard/design/web-dashboard-design.md).

A proxy in front of Claude Code names another maker's model `anthropic/claude-ccr-h`, followed by the real name in hexadecimal digits. The importer stores the real name, such as `Z.AI/glm-5.3`, and drops a leading `anthropic/` (`model_name` in `normalize.py`).

A line that another session already has is a copy and is not stored (DSGN-CO of the web dashboard). A transcript re-import updates the session row in place and adds only lines not stored before (`auto_import.py:208-226` at `634adf1`). A session stored from its transcript is not read again from its hook directory, so no prompt is stored twice (QUES-P). A hook-directory re-import does not refresh everything. `import` replaces the session row (`import_data.py:80`), but it inserts tool calls and file operations only when they are new (`import_data.py:206,227`). A tool call first imported with only its before-record keeps an empty result and a zero duration after later imports. Skill counts follow one rule since walter-worker PR #144. Each importer adds 1 to `skills.total_calls` for each skill call it has not stored before. The hook importer reads the skill's name from the field `skill`, which Claude Code sends, and from `name` in older data (QUES-E).

`Stop` fires only after a finished reply. When the user interrupted a reply or closed the terminal, the last prompt and the work after it were missing: in session `b433a4a3` of 2026-12-12 the last prompt and 14 minutes of work. So `import-session` also runs at the end of a session. When its payload names the event `SessionEnd`, it then imports again every session of the database whose transcript is newer than its last import (`catch_up` in `auto_import.py`), because a closed terminal may fire no hook at all. On 2026-12-14 this took 1.9 seconds for 86 transcripts on a copy of the real database; the hook runs it detached, so nobody waits. A session the database does not know stays out: every session with hooks is in it after its first reply or its end, and the others, such as test runs, had their hooks off.

A session in which nothing happened (it was opened and left, or only a setting was changed) is not stored by `once`, `import-session`, or `repair`. Rows of such sessions from earlier imports stay.

This implements PRD-D, with these gaps: the transcript path stores few tool results (QUES-I); `once` skips the hook directory whenever a transcript with the same id exists (QUES-D); hook-directory re-imports are not repeatable and leave stale tool calls (QUES-E).

The import works out the project of a session from the folder it ran in, as PRD-J says.

`normalize.py` gives every importer one form for times (UTC, such as `2026-12-01T17:00:01.000Z`) and one name for a tool: `bash` of OpenCode is `Bash`. The counts of a session are taken from its stored rows. Its duration is its active time: a gap of more than 30 minutes counts as idle. This implements PRD-S. A hook writes the local time with its offset, such as `2026-12-01T09:00:01-0800`, and the import turns it into UTC, for a prompt, a tool call, a file operation and the first and last use of a skill. `repair` does the same with rows stored before 2026-12-26: the offset in the text says exactly which ones they are, so nothing is guessed (QUES-R).

This clause covers PRD-K, PRD-L, PRD-M, PRD-N, PRD-O, PRD-P, PRD-Q.

### DSGN-D — Correction detector

The detector skips empty prompts, slash commands, and one-word prompts. It gives the lowercased prompt a score from a fixed list of weighted correction phrases. An explicit correction phrase, such as "you should have" or "I told you", is enough on its own to write a trace, while a weak word such as "no" or "stop" is not. A trace is written when the score is at least 0.8, or at least 0.9 for prompts longer than 300 characters. The phrase list and its weights are an internal detail of `on-correction.py:26-37` and may change without changing this contract.

The trace is `~/.ww/analytics/traces/correction-<timestamp>.md`, with a draft status, the score, the first 200 characters of the prompt, and empty sections for what was wrong, the expected behavior, and the fix. Two corrections in the same second overwrite each other, and nothing in this repository reads the traces yet. After writing, the detector prints `correction trace written: <path>` on standard output (`on-correction.py:103`). Because Claude Code adds a `UserPromptSubmit` hook's standard output to the model's context (DSGN-B), the model sees that line (QUES-N). The detector finds the home directory with `Path.home()`, so with `HOME` unset it writes into the real home directory (DSGN-B).

This implements PRD-F. The detector's positive case and its negative cases are tested (TST-F in the test plan; QUES-G).

### DSGN-E — Privacy and retention

Prompts, tool inputs, tool results up to 10,000 characters, assistant text, working folders, file paths, and branch names are stored in plain text. Nothing is redacted, which does not meet PRD-G (QUES-A). Nothing is sent off the machine. Messages are stored whole; tool results are cut at 10,000 characters, since the full output stays in the transcript (ARD-F).

Raw session directories are deleted by the curator of the [memory platform](../../memory-platform/design/memory-platform-design.md) feature (its DSGN-D). It deletes a directory when the directory's session id is in the database, the directory is older than 30 days, the weekly curator run is due, and mem0 is available (`curator.py:95-109`, `cli_memory.py:462-479`). An id in the database does not mean this directory was imported. `once` puts the id there from the transcript and skips the hook directory (`auto_import.py:319-345`), so the tool results and durations in `tools.jsonl` are deleted after 30 days without ever reaching the database (QUES-K). Since PR #22 the Stop hook puts every session's id there after its first reply.

The file of an asked model's call is removed by the import 48 hours after the call began, once its seats have ended and are stored. It holds no text and no answer (walter-worker-swarm PRD-BE).

The database, `index.jsonl`, and the traces are never pruned. `_unattributed/` is not pruned either, because no import stores it (DSGN-B). There is no delete command, and uninstall keeps `~/.ww/analytics/`. This implements PRD-H, except for the data loss in QUES-K.

### DSGN-F — The desktop alert

Claude Code sends the event `Notification` when it waits for a permission, an answer or the next prompt. `on-notification.sh` then shows one alert with `notify-send`, or with `osascript` on macOS. The title holds the folder's name and, in tmux, the session's; the message is passed as it is, never through a shell.

No alert comes within 30 seconds of the last one of the same session, in a terminal that raises its own (ghostty, kitty, iTerm), or without a notifier. The setting `hooks.notify`, `WW_NOTIFY=0` or the file `~/.ww/notify-off` switches it off. The hook always exits 0. This implements PRD-R.

### DSGN-G — Sessions of Codex

This implements PRD-T. Codex keeps one file for each session, `sessions/<year>/<month>/<day>/rollout-<time>-<id>.jsonl`, in `~/.codex` or in the folder that `CODEX_HOME` names. It only adds lines to the file. `codex.py` reads it; what is said here was read from files of Codex 0.154.0.

| Stored | Taken from |
|---|---|
| Prompts and replies | The items `UserMessage` and `AgentMessage`. The conversation that is sent to the model is not used, because it also holds texts that Codex added |
| Tool calls | The calls and their outputs. A shell command is stored as `Bash` and a patch as `Edit`, so that the pages count them with those of the other agents |
| Error and duration | The item of the finished command or patch. Without one, the exit code in the output; a call that a hook refused is an error |
| Changed files | The item `FileChange` |
| Tokens | One record for each reply. Codex counts tokens from the cache as input too; they are taken out, as they are for the other agents |
| Model, folder, branch | The first line and the start of each turn |

Codex 0.180 can give a child command completion its own ID. The importer
first checks native call and response IDs in the same rollout. An independent
child is attributed only when one recorded exec call encloses a single native
completion in the same turn and has a recorded output. When the script has a
`cmd` field, its literal command must match the completion. When the field is
absent, the call must have no overlapping exec call and exactly one output
with a script header and a separate structured result. The result must
corroborate the native status, exit code, output and duration before conversion
to milliseconds. The two times may differ by up to 50 microseconds to allow
for the observed difference between wrapper and native timings. A zero wrapper
time only corroborates a zero native duration. JSON appearing
in stdout is never searched for a result (#441). Concurrent, interrupted and
multi-command results without a proven match leave duration unknown. Replaying
a rollout fills confirmed durations on existing rows (#339).

A Codex 0.180 exec script can return a running shell's `session_id` and later
poll it with `write_stdin`. The launch and the polls must identify one handle
in the same turn and rollout. The launch must name the literal command, and
the unique native completion must occur after the launch call and before the
terminal poll returns. Its status and exit code must agree with the terminal
poll. The launch and successive poll output chunks, joined in order, must
match the native aggregate. Only the launch receives the shell
failure and native duration. The poll's timing measures the poll itself and
does not supply the shell duration. Ambiguous or reused handles remain
unattributed (#464).

An exec launch or poll can yield a cell before returning its shell result.
A sequence of `functions.wait` calls in the same turn follows that cell
until one returns the structured shell result. Each wait starts after the
preceding reply. Cell IDs can contain a colon, and a wait can omit its namespace. A cell that is reused or has conflicting wait records
provides no shell result. The original launch still owns the confirmed
failure and duration (#527).

The literal command first tries to match a unique completion before the first
yield. A wait that returns the final shell result directly can then match a
later completion by literal command, status, exit code and output. An exec
that runs a different literal command can still match its own completion.
Overlapping calls that could own the same completion leave it unattributed.

The first line of an exec wrapper's native output header can report
`Script failed` even when no shell command completed. This marks the wrapper
call as failed. Shell duration comes only from an attributed shell completion
(#509).

A completion for a recorded running handle stays with that handle while
terminal evidence is pending. An overlapping wrapper running the same
command cannot take that completion on the strength of timing alone.
The overlapping wrapper can still match its own single unreserved completion
using the literal command or the corroborated helper result above.

A `write_stdin` poll can share a `Promise.allSettled` group with one
`exec_command`. The importer reads the two settled results from separate
output blocks in array order. It recognizes two indexed `text` calls or one
`for…of` loop that prints each entry. The poll must still corroborate the
native completion for its handle. A readable running result contributes its
output before the terminal poll. If the group result is unreadable, a later
standalone poll can still confirm the launch when the available chunks match
the complete native output. Duplicate group replies leave the chain
ambiguous. The neighboring command can match a single
unreserved native completion by literal command even when the group output is
unusable. When several unreserved completions are present, the neighbor's
structured result must identify one of them before the literal command is
checked (#546).

A sub-agent has a file of its own, whose first line names the session it works for. Its calls and tokens count there, as PRD-O asks. A file of a review or another task that Codex starts for itself names no session and is left out.

The Stop hook and `once` import a Codex session as they do a transcript: again when a file changed, and only new lines are added. A session has no price, because Codex writes none. The files are read without a switch, as those of Claude Code are.

Three limits are known. Codex once wrote prompts and replies in another form, which is read too, but the importer was tried on no real file of that kind. A session that goes on from another one under a new id may bring its old calls along, and they are not told apart. The name a user gave a session is not stored.

The first Codex SessionStart records the active feature from the checkout by
the same marker rules as the edit gate. Import and Live use that snapshot when
available. Resuming and replaying a session preserve its captured feature. An
old rollout without a snapshot has an unknown feature, even if its checkout
has an active feature today (#340).

### DSGN-H — A session of Codex while it runs and when it ends

This implements PRD-U. Codex runs the hooks of `hooks/hooks.json`. Two moments it tells in its own way, so `.codex-plugin/plugin.json`, the manifest that only Codex reads, names a second file, `hooks/codex.json`. Claude Code never sees that file.

| Moment | Event of Codex | What the hook does |
|---|---|---|
| Codex asks for a permission | `PermissionRequest` | `on-notification.sh` sets the state to waiting and shows the desktop alert (DSGN-F). It prints nothing, because an answer would decide for the user |
| The user stops a turn | `Interrupt` | `on-interrupt.sh` sets the state to idle |

`common.sh` reads from each payload which agent sent it, by the rule of `in_codex` in `feature_gate.py`. The agent is written into `session.yaml`, `index.jsonl` and the state record, whose line `agent` the Live page reads.

**Whether it still runs.** Codex has no list of its running sessions as Claude Code has. The start hook writes down the process of the session, and the session is open while that process runs. A session whose process was not written down becomes unknown after 30 minutes without an event. The Live page finds its window by the title and answers it as [DSGN-EG](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg) of the web dashboard says. In Codex 0.180.0 the hooks run in a background server that all windows share. The process is then that of the server, so such a session stays open as long as the server runs, also when its window is closed, unless its end is told.

**How full it is.** The last `token_count` in the session's file gives the tokens and the size of the model's window.

**When it ends.** The summary reads the database. The handoff reads the prompts and replies from the session's file, and the lessons read those and the calls with their results. What Codex tells its model, and data only the model can read, is left out: it would fill most of the room.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| How Claude Code treats a hook that exits non-zero or prints output | AI 查 | Answered in DSGN-B: exit 2 blocks, other non-zero codes do not, and `UserPromptSubmit` output reaches the model; https://docs.claude.com/en/docs/claude-code/hooks |
| Whether `index.jsonl` is still needed | 人决定 | QUES-F; nothing reads it |
| What to redact, and whether redaction belongs in the hooks or the importer | 人决定 | QUES-A |
| Whether to merge transcript and hook data | 人决定 | QUES-I, QUES-D; valid hook JSON was answered by PR #23 (QUES-J) |
| Whether the detector's output line should reach the model | 人决定 | QUES-N |

## Testing Decisions

Hooks are tested by running them with a sample payload against a temporary home directory; importers and migrations are tested against temporary databases. The cases are in the [test plan](../test-plan/analytics-listener-test-plan.md).

## Out of Scope

The dashboard, session summaries, knowledge cards, and hook registration are specified elsewhere, as listed in the [PRD](../prd/analytics-listener-prd.md#out-of-scope).

## Further Notes

The installer also registers an OpenCode analytics plugin when the directory `.opencode/coworker-analytics` exists in the checkout and the file `~/.config/opencode/config.json` exists (`setup/install.sh:712-713` at `634adf1`). The directory is part of the repository again. Where it is missing, no plugin is registered, and OpenCode sessions still reach the database, from `opencode.db` (DSGN-C). The plugin records nothing of what is said and done: it starts an import when a turn ends (DSGN-C), starts the session summary when OpenCode quits, asks for `ww state-update` before a compaction, and holds the rules of a session (walter-worker DSGN-N). For the Live page it has the state of each session written, and its process into `~/.ww/analytics/sessions/<id>/`, without a `session.yaml`, so the importer passes that folder over (web-dashboard DSGN-EH). Folders it wrote before 2026-12-26 have `ide: "opencode"` in their `session.yaml`, and `once` still skips them (QUES-S).

## Alternatives Considered

Writing hook events straight into SQLite was rejected; the reason is UNKNOWN, and a likely one is that a hook interrupted mid-write could leave a locked or damaged database, and every hook would need the Python package. Relying only on Claude Code transcripts was rejected because they carry no tool durations (ARD-C). Since 2026-12-14 the importer works a call's duration out from the times of the call and of its result (DSGN-C).

## Drawbacks

Data is duplicated: once in the session files, once in the database. The Stop hook imports only the transcript, and `once` then skips the hook folder, so hook tool results do not reach the database (QUES-I).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A hook slows or breaks the session | Writes ignore failure; gaps in QUES-B |
| The Stop hook's curator check is slow on every turn while mem0 is unavailable or a run fails | Not mitigated today; Claude Code's default hook limit is the only bound (QUES-M) |
| Records are lost silently: hook data is pruned without ever being imported | Not mitigated today (QUES-K); invalid hook lines were fixed by PR #23 (QUES-J) |
| Secrets end up in the database | Not mitigated today (QUES-A) |
| The disk fills with old sessions | Directories whose session id is in the database and that are older than 30 days are pruned (DSGN-E); the database grows without limit |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| **QUES-A** | Prompts and tool inputs, which can contain API keys and passwords, are stored unredacted. Should the hooks or the importer redact known secret patterns, as PRD-G requires? | No redaction exists; see `on-user-prompt.sh:14-17` and `on-pre-tool.sh:14` at `a0f4ce0`, now `record.py:27-32` at `634adf1`. | cicidi | yes |
| **QUES-B** | `on-stop.sh`'s last write and `on-correction.py`'s file write are unguarded, so a write failure makes the hook exit non-zero. Guard them? | `on-stop.sh:48-49` and `on-correction.py:85-102` at `a0f4ce0`. | cicidi | no |
| **QUES-C** | The sequence counter had no lock, so concurrent hooks could share a number. Lock it, or accept? | `common.sh:39-45` at `a0f4ce0`. Fixed by PR #23 (`634adf1`): `record.py` takes the number under an operating-system file lock (`fcntl`), so only one hook at a time advances it. | cicidi | no |
| **QUES-D** | `once` skips sessions already imported, so a session imported mid-run is never completed, and hook data is ignored when a transcript exists. Re-import open sessions and merge both sources? | `auto_import.py:310-345` at `a0f4ce0`. Partly fixed by walter-worker PR #22, merged as `a91ebbd`: the Stop hook re-imports the transcript after every reply. Hook data is still skipped. | cicidi | no |
| **QUES-E** | `import` adds to `skills.total_calls` again on each run, keeps a tool call's empty result and zero duration once stored, and counts skills per session while the transcript importer counts per call. Make re-imports repeatable and give `total_calls` one meaning? | `import_data.py:206-211,232-253` and `auto_import.py:149-154` at `a0f4ce0`. PR #22, merged as `a91ebbd`, has the transcript importer count each skill call once across re-imports. The hook importer reads `args.name`, but Claude Code sends `skill`, so it counts no real skill (`import_data.py:241` at `634adf1`). Walter-worker PR #144 fixed the name and the repeated count (TST-N); the empty result and the zero duration remain. | cicidi | no |
| **QUES-F** | Nothing reads `index.jsonl`, and its counts describe only the first turn. Remove it? | `on-stop.sh:30-49` at `a0f4ce0`. | cicidi | no |
| **QUES-G** | The only positive test for the correction detector is marked expected-to-fail and sends a differently shaped payload. All four detector tests also run a hook path that does not exist (`parents[3]` points one folder above the checkout), so the three negative tests pass without running the detector. Fix the tests? | `tests/python/test_correction_detector.py:10,16,29` at `a0f4ce0`. Fixed by PR #51 (`78f0335`): the tests run the hook at its real path with the payload Claude Code sends, and the positive test passes. | cicidi | no |
| **QUES-H** | Closed: both are stored, for each session and, since 2026-12-14, for each reply (DSGN-C). OpenCode token and cost figures are selected but not stored, and no importer fills the token columns for Claude Code sessions. Store them? | `auto_import.py:272-294` at `a0f4ce0`. | cicidi | no |
| **QUES-I** | Partly settled 2026-12-14: durations and closed time come from the transcript; against 536 calls whose tool gives its own time, the median difference is 63 ms, and a wait for the user's approval is included. Open for branch, feature, and tool results. At `a0f4ce0` the transcript importer dropped the user's typed prompts and left branch, feature, closed time, tool results, and durations empty. `once` then skips the hook copy, and `import` cannot add results to calls already stored. Merge the hook data? | `auto_import.py:127-134,143-147,180-184,310-345` at `a0f4ce0`; reproduced in `../raw/review/2026-11-24-spec-review-analytics-listener-gaps.md`, finding C1. PR #22, merged as `a91ebbd`, stores typed prompts. Since then every session is imported from its transcript first, so a hook tool result no longer reaches the database once the Stop hook has imported the session. | cicidi | yes |
| **QUES-J** | The hooks wrote lines that are not valid JSON when a field contained a newline, the payload was not JSON, or `duration_ms` was null, and the importer skips them silently; about 19% of tool records on the owner's machine do not parse. Emit each whole record from one `json.dumps` call? | `on-pre-tool.sh:9-15`, `on-post-tool.sh:10-19`, `on-user-prompt.sh:13-21` at `a0f4ce0`; counts in `../raw/review/2026-11-24-spec-review-analytics-listener-gaps.md`, finding C2. Fixed by PR #23 (`634adf1`): `record.py` builds each record with one `json.dumps`. Lines written before the fix still do not parse. | cicidi | no |
| **QUES-K** | The curator deletes a hook directory when its session id is in the database, even when only the transcript was imported, so tool results and durations that never reached the database are deleted after 30 days. Prune only directories that were imported? | `curator.py:95-109` with `auto_import.py:319-345` at `a0f4ce0`. | cicidi | yes |
| **QUES-L** | `on-stop.sh` creates `_unattributed/session.yaml`, and `import` then stores `_unattributed` as a session, after which the curator may delete it. Skip `_` names in `import` and stop creating the file? | Half done: `import` runs `run_once`, which skips the folder; the file is still made. `on-stop.sh:13-19`, `import_data.py:294-299`, `curator.py:103-109` at `a0f4ce0`. | cicidi | no |
| **QUES-M** | The Stop hook runs the curator check synchronously on every turn, and while mem0 is unavailable or a run has errors the stamp is never written, so each turn loads mem0 or reruns the curator. Bound or background it? | `on-stop.sh:28`, `cli_memory.py:462-484`, `mem0_client.py:73` at `a0f4ce0`. | cicidi | no |
| **QUES-N** | The correction detector prints `correction trace written: <path>`, which Claude Code adds to the model's context. Should that line reach the model? | `on-correction.py:103` at `a0f4ce0`. | cicidi | no |
| **QUES-O** | The after-record stores the tool response as Python `str()` text, not JSON. Store JSON instead? | `on-post-tool.sh:17` at `a0f4ce0`; unchanged in `record.py:39` at `634adf1`. | cicidi | no |
| **QUES-P** | After the Stop hook has imported a session, `import` writes its messages again under other numbers, so prompts are stored twice. Use one numbering? | Closed by walter-worker PR #27: `import` is the same pass as `once` and skips the hook directory of a stored session. `auto_import.py:135,162` and `import_data.py:95-138` at `634adf1`; reproduced in `../raw/review/2026-11-24-spec-review-analytics-listener-pr22-gaps.md`, finding I1. | cicidi | no |
| **QUES-Q** | A last turn the user interrupts fires no `Stop`, and `once` skips the session, so that prompt never reaches the database. Import on SessionEnd too? | Answered 2026-12-14: yes. `on-session-end.sh` imports too, and catches up on the other sessions (DSGN-C). Claude Code hooks reference, read 2026-11-24; `auto_import.py:352` at `634adf1`. | cicidi | no |
| QUES-R | A tool call read from hook records keeps the hook's local time; all other times are UTC. Convert it too? | Tried 2026-12-26 (`import_session` in `import_data.py`). **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; built, and `repair` corrects the rows stored before (DSGN-C). | cicidi | no |
| QUES-S | The OpenCode plugin writes a folder for each session that no importer reads, since sessions come from `opencode.db`. Stop writing it? | **Answer (2026-12-26, the lead, on the owner's order to decide):** yes; built. Every reader of `~/.ww/analytics/sessions/` was looked up first: the Live page, the handoff, the edit gate, the facts of a session and the outcome of a session read files that only Claude Code's hooks write, the curator only deletes folders whose session the database knows, and memory capture reads the output of `opencode export`. Since 2026-12-28 a folder with the process of the session alone is written for the Live page (Further Notes). | cicidi | no |

## Reversibility

Removing the hook entries from `~/.claude/settings.json`, or running the uninstaller, stops recording. Recorded data stays until the user deletes `~/.ww/analytics/`. The database can be rebuilt from the session files and transcripts that still exist.

## Terms

| Term | Meaning |
|---|---|
| Hook | A command Claude Code runs on an event, registered in `~/.claude/settings.json` |
| Hook payload | The JSON object Claude Code writes to a hook's standard input, with the session id, the transcript path, and the event's fields |
| JSONL | A text file with one JSON object per line, appended to and never rewritten |
| Transcript | The file Claude Code itself keeps for each session under `~/.claude/projects/` |
| Turn | One user prompt and the assistant's full response to it; Claude Code fires the `Stop` event at the end of each turn |
| Curator | The weekly maintenance job of the [memory platform](../../memory-platform/design/memory-platform-design.md) feature, which among other steps prunes old session directories |
| mem0 | The library the memory platform uses to store and search short lessons; the curator does not run without it |
| OpenCode | Another AI coding tool in the terminal; walter-worker reads its sessions from its database |
| Codex | The coding agent of OpenAI; walter-worker reads its sessions from the files Codex keeps |
| SessionEnd | The Claude Code event fired once when a session ends; the memory platform's summary hook runs on it |
| Python `str()` text | The way Python prints a value, for example `{'a': 'b'}` for a dictionary; it is not JSON |
| Write-ahead logging | A SQLite mode that lets readers and a writer work at the same time |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0` with the 13 required sections; gaps recorded as QUES-A to QUES-H (ARD-A, ARD-D) |
| 0.3 | 2026-11-24 | Review fixes: Stop fires per turn; DSGN-B fallback and quarantine claims corrected; transcript importer, re-import, and pruning gaps stated; DSGN-D reduced to its contract; memory platform linked; `file:line` evidence added; QUES-I to QUES-O added (ARD-D, ARD-E) |
| 0.4 | 2026-11-24 | QUES-D, QUES-E, QUES-I, and QUES-J note what open PR #22 changes; master behavior unchanged |
| 0.5 | 2026-11-24 | PRs #22 and #23 merged: Stop imports the transcript; QUES-C and QUES-J fixed; QUES-D partly; QUES-I keeps blocking for hook results; ARD-F |
| 0.6 | 2026-11-24 | Review fixes: default hook limit, QUES-P and QUES-Q added, QUES-E skill key, citations moved to `634adf1`, ARD-B reason UNKNOWN, Hook payload term |
| 0.7 | 2026-12-14 | DSGN-C: prompts sent while Claude was working are stored |
| 0.8 | 2026-12-14 | DSGN-C: the session's name is stored |
| 0.9 | 2026-12-14 | QUES-Q answered: the end of a session imports too and catches up on the others; empty sessions are not stored |
| 0.10 | 2026-12-14 | The transcript importer keeps the answers of memory lookups |
| 0.11 | 2026-12-14 | The table `replies`; OpenCode is described as it is imported today, and QUES-H is closed |
| 0.12 | 2026-12-14 | The transcript importer stores the duration of a tool call |
| 0.13 | 2026-12-14 | DSGN-C: the model and the cost of a reply |
| 0.14 | 2026-12-14 | DSGN-C: the sub-agents of Claude Code count in the session that started them |
| 0.15 | 2026-12-14 | Where the cost of a Claude Code session comes from; the summary at the end of a session |
| 0.16 | 2026-12-25 | DSGN-C and QUES-E: the hook importer counts each skill call once (walter-worker PR #144) |
| 0.17 | 2026-12-25 | DSGN-D and QUES-G: the detector's tests were fixed by PR #51 and pass |
| 0.18 | 2026-12-26 | The clauses name the new requirements PRD-I to PRD-Q; DSGN-C: `import` is the same pass as `once`, `repair`, an interrupted turn, durations |
| 0.19 | 2026-12-26 | The state file and the command on the Live page told apart (PRD-I, web-dashboard ARD-DM) |
| 0.20 | 2026-12-26 | From the backfill of 2026-12-12: DSGN-F (desktop alert), one stored form; QUES-R and QUES-S; QUES-P closed; `import` leaves `_unattributed` out |
| 0.21 | 2026-12-26 | DSGN-C: copies of a resumed session are not stored; the table `session_relations` |
| 0.22 | 2026-12-26 | DSGN-C: the times of hook records are stored in UTC; the OpenCode plugin writes no session folder; QUES-R and QUES-S answered |
| 0.23 | 2026-12-27 | DSGN-C: a damaged line of a transcript no longer keeps the whole session out |
| 0.24 | 2026-12-27 | DSGN-C: damaged hook records and OpenCode entries, `/undo` in OpenCode (ARD-G), `CLAUDE_CONFIG_DIR` and `XDG_DATA_HOME`, no branch without a folder |
| 0.24.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.24.2 | 2026-12-27 | Problem Statement, Alternatives and QUES-I agree with DSGN-C: durations come from transcripts since 2026-12-14 |
| 0.25.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.26.0 | 2026-12-28 | DSGN-G: sessions of Codex (cicidi/walter-worker#251) |
| 0.27.0 | 2026-12-28 | DSGN-H: a running and an ended session of Codex (cicidi/walter-worker#251) |
| 0.27.1 | 2026-12-28 | Further Notes: what the OpenCode plugin does (cicidi/walter-worker#273) |
| 0.27.2 | 2026-12-28 | DSGN-C: the first opening of a new database by several processes waits instead of failing |
| 0.27.3 | 2026-12-28 | DSGN-H: how the Live page answers Codex, and what 0.180.0 changes (cicidi/walter-worker#275) |
| 0.28.0 | 2026-12-28 | DSGN-C, DSGN-E: the records of asked models (cicidi/walter-worker#277) |
| 0.28.1 | 2026-12-28 | Further Notes and QUES-S: the OpenCode plugin has the state and the process written for the Live page (cicidi/walter-worker#273) |
| 0.28.2 | 2027-01-02 | DSGN-C: each repair reserves its own backup file (#490) |
| 0.28.3 | 2026-12-30 | DSGN-C: when `repair` counts an OpenCode session as a duplicate (cicidi/walter-worker#420) |
| 0.28.4 | 2027-01-02 | DSGN-C: unnamed sessions compare their stored folder and project; a session family, empty call ids, empty arguments and a stored root holding the calls (cicidi/walter-worker#420) |
| 0.29.0 | 2027-01-01 | DSGN-C: the OpenCode plugin imports after each turn, and `ww check` says when sessions of OpenCode do not reach the database |
| 0.29.1 | 2027-01-02 | DSGN-G: count explicit exec wrapper failures (#509) |
| 0.29.2 | 2027-01-02 | DSGN-C: each import replaces its gap timer; a late timer does nothing (cicidi/walter-worker#520) |
| 0.30.0 | 2027-01-02 | DSGN-C: the import after a turn states PRD-V, a failure to start it never leaves the plugin and the next turn tries again at once (cicidi/walter-worker#518) |
| 0.30.1 | 2027-01-02 | DSGN-G: follow yielded exec cells through wait to preserve shell results (#527). |
| 0.30.2 | 2027-01-02 | DSGN-G: attribute grouped polls and preserve later standalone polling and independent helper results (#546). |
