---
feature: analytics-listener
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — Design: import

This is a part of the [analytics listener design](analytics-listener-design.md) (file `analytics-listener-design.md`). The entry file describes the importers as they were at commit `634adf1`, in its sections DSGN-B, DSGN-C, and DSGN-D. Three pull requests changed them afterwards: PR #25 (commit `67434cf`), PR #27 (commit `d75fd65`), and PR #34 (commit `7891f52`). This part describes the importers as they are at commit `aee499f`. Where this part and the entry file disagree about an importer, this part is the later reading of the code. The requirements are PRD-L to PRD-P in the [PRD part](../prd/analytics-listener-prd-session-hooks-and-import.md).

Every statement below was read from the code at commit `aee499f`, in `src/coworker/analytics/` (`auto_import.py`, `import_data.py`, `normalize.py`, `repair.py`, `db.py`) and `src/coworker/cli_analytics.py`. The tests named in each section show the behaviour. No importer was run to write this document.

## Terms

| Term | Meaning |
|---|---|
| Importer | Code that copies recorded sessions into the SQLite database `~/.coworker/analytics/analytics.db`. |
| Transcript | The file Claude Code writes for each session, one JSON object per line, under `~/.claude/projects/<folder>/<session id>.jsonl`. |
| Hook directory | The directory `~/.coworker/analytics/sessions/<session id>/` that the hooks write (entry design, DSGN-A). |
| OpenCode database | The SQLite file `~/.local/share/opencode/opencode.db`, which OpenCode writes for itself. walter-worker opens it read-only. |
| Sub-agent session | A session that another session started to do part of its work. OpenCode stores it as a session with a parent. |
| UTC | Coordinated Universal Time, the time standard without a local offset. |
| Token | The unit in which a language model counts text it reads and writes. |
| Active minutes | The minutes of a session in which something happened: the sum of the gaps between one stored event and the next, leaving out every gap longer than 30 minutes. |

## DSGN-I: One stored shape for every source

This section implements PRD-L. It was read from `normalize.py` and from `_write_stats` in `auto_import.py`. The tests are `test_utc_iso_accepts_every_stored_format`, `test_project_from_cwd`, `test_project_from_slug`, and `test_canonical_tool_and_minutes` in `tests/python/test_analytics_normalize.py`.

Before PR #27 each importer wrote its own form. The module comment in `normalize.py` records what went wrong: OpenCode times were local without an offset, hook times carried an offset such as `-0800`, transcript times ended in `Z`, and one project appeared under both its name and its transcript folder name. The importers now share four rules.

| Field | Rule at `aee499f` |
|---|---|
| Session start and end time | Stored as `YYYY-MM-DDTHH:MM:SS.mmmZ` in UTC. The rule accepts a time with `Z`, with an offset, without an offset (taken as local time), or as milliseconds since 1970. A value that cannot be read is stored as an empty string. |
| Project | The folder name that follows `/project/` in the session's working directory. The home folder itself is named `home`. Any other folder is named by its last path part. When a transcript records no working directory, the project is worked out from the transcript folder name, so that `-home-u-project-repo` becomes `repo`. |
| Tool name | OpenCode's lower-case names of twelve built-in tools are stored with Claude Code's capitals, so `bash` is stored as `Bash`. Every other tool name is stored unchanged. |
| AI tool name | `claude-code` for Claude Code and `opencode` for OpenCode. The older value `claude` is rewritten to `claude-code` by the hook-directory importer and by `repair`. |

Session counts are computed from the stored rows after each import, not counted separately while reading the source. For one session, `session_stats.message_count` is the number of its `messages` rows, `tool_count` is the number of its `tool_calls` rows, `skill_count` is the number of those whose tool is `Skill`, and `turn_count` is the number of its messages of type `user`. `duration_min` holds the active minutes defined above. When a session has no stored event with a time, `duration_min` falls back to the minutes between its start and end time.

One gap is known. The hook-directory importer normalizes the session's start and end time but stores the time of each message and tool call as the hook wrote it, which is local time with an offset (QUES-W).

## DSGN-J: Importing a Claude Code transcript

This section implements PRD-M. It was read from `import_claude_jsonl` in `auto_import.py`. The tests are in `tests/python/test_auto_import.py` and are named in the text.

The importer reads the whole transcript and writes one session. It can run again on the same transcript at any time: rows that are already stored are left in place, and only new lines add rows.

**Session row.** The session id is the transcript's file name. The project follows DSGN-I, from the first working directory found anywhere in the transcript, so every row of the session carries the same project (`test_import_claude_jsonl_project_for_ops_before_cwd_is_seen`, `test_import_claude_jsonl_project_from_folder_slug_when_no_cwd`). The start time is the time of the first user or assistant entry and the end time is the time of the last one. The model is the last model named by an assistant entry. When assistant entries name only the placeholder `<synthetic>`, the model is taken from the transcript's `api-request` entries (`test_import_claude_jsonl_model_from_api_request`, `test_import_claude_jsonl_assistant_model_wins_over_api_request`). The importer does not set the session's `feature` or `branch`; a new row has both empty, and an existing row keeps what it had (QUES-I in the entry file).

**Messages.** Only entries of type `user` or `assistant` become messages. A user entry is stored when it holds a prompt string that the user wrote, whatever way it was entered: typed, queued while a turn was running, accepted from a suggestion, or sent by the `claude -p` command. A string that Claude Code inserted itself is not stored; these are entries marked `isMeta` and entries whose `promptSource` is `system`. Other entries are stored as the text blocks they contain, joined by line breaks, and an entry with no text stores no message. The entries that replay the whole request sent to the model, and the skill bodies Claude Code inserts, are therefore no longer messages (`test_import_claude_jsonl_keeps_every_prompt_the_user_wrote`, `test_import_claude_jsonl_skips_injected_entries`).

**Tool calls.** Tool calls are read from assistant entries only, and each call id is stored once. The request-replay entries repeat earlier tool calls; the code comment records that reading them had counted one session's 437 tool calls as 838 (`test_import_claude_jsonl_ignores_replayed_tool_calls`). Each call stores its tool name, its arguments, and its time. The call's outcome is read from the matching result block in a later user entry and stored in the column `tool_calls.is_error`.

| Value of `is_error` | Meaning |
|---|---|
| 1 | The tool reported a failure. The first 500 characters of the error text are stored in `result`. |
| 0 | The tool returned normally. The result text is not stored. |
| empty (NULL) | No result was seen yet, or the row was written before this column existed. |

A result often arrives after its call, so a later import fills the outcome of a call stored by an earlier one (`test_import_claude_jsonl_records_tool_errors`). The transcript importer does not store how long a call took.

**Tokens and cost.** The importer adds up the usage figures of the assistant entries, once per message id: input tokens, output tokens, thinking tokens, tokens read from the cache, and tokens written to the cache. It stores them in `session_stats`. It always stores a cost of 0 for a Claude Code session, because a transcript carries no price (QUES-V).

**Skills and file operations.** These follow the entry file's DSGN-B and DSGN-C unchanged: a `Skill` call names its skill in the argument key `skill` or, for older data, `name`; a call already stored is not counted again in the `skills` table.

## DSGN-K: Importing OpenCode sessions

This section implements PRD-N. It was read from `import_opencode` in `auto_import.py`. The tests are `test_import_opencode_full_session` and `test_import_opencode_skips_unchanged_and_reimports_updated`.

The OpenCode database is the only source for OpenCode sessions. Before PR #27 the importer stored only an id, a model, and a creation time for each OpenCode session, and the OpenCode plugin's hook directories added a second copy of each session under a generated id. Now the importer reads the session, its messages, and its tool calls from the OpenCode database, and the import skips the plugin's hook directories (DSGN-L).

A sub-agent session is counted inside the session that started it, following the chain of parents to the top. Its tool calls, tokens, and cost are added to that top session, and it gets no row of its own. Its text is not stored as messages, because a sub-agent's prompts are not the user's conversation.

For each top session the importer stores the following.

| Stored value | Source in the OpenCode database |
|---|---|
| Session id, working directory, start time | The session's own row |
| End time | The latest update time among the session and its sub-agent sessions |
| Model | The model of the last assistant message of the top session, or else the session's own model field |
| Messages | The text parts of the top session's messages, one stored message per OpenCode message. Parts that OpenCode marks as synthetic are left out. |
| Tool calls | Every tool part of the session and its sub-agent sessions: tool name (DSGN-I), arguments, time, duration in milliseconds, and the first 2,000 characters of the output, or of the error when the call failed |
| `is_error` | 1 when OpenCode's status for the call is `error`, 0 when it is `completed`, empty otherwise |
| Tokens and cost | The sums over the session and its sub-agent sessions; the cost is rounded to six decimal places |

A session is imported again only when OpenCode updated it, or one of its sub-agent sessions, after the last import. A second import does not add a second copy of any tool call. When the OpenCode database is missing or cannot be read, the importer imports nothing and reports no error.

## DSGN-L: The import commands and what they skip

This section implements PRD-O and replaces the `import` and `once` rows of the command table in the entry file's DSGN-C. It was read from `run_once` in `auto_import.py` and from `cli_analytics.py`. The tests are `test_run_once_reimports_changed_transcript`, `test_run_once_skips_opencode_hook_dirs`, and `test_run_once_hooks_skips_dot_and_underscore_dirs`.

| Command | What it does at `aee499f` |
|---|---|
| `coworker analytics import` | Runs every importer once, as described below. |
| `coworker analytics once` | Does the same as `import` and prints the counts in a different layout. |
| `coworker analytics daemon` | Runs the same pass every 30 minutes until stopped. Nothing in walter-worker starts it. |
| `coworker analytics import-session` | Imports the one transcript named in a hook payload on standard input. The Stop hook runs it after every reply (entry design, DSGN-C). |
| `coworker analytics repair [--db PATH]` | Repairs a database written by the earlier importers (DSGN-M). |

One pass reads the three sources in this order.

1. **Claude Code transcripts.** Every `*.jsonl` file one level below `~/.claude/projects/` is a session. A transcript is imported when its session is not in the database yet, or when the file was changed after the session's last import. Otherwise it is skipped. A transcript that fails to import is reported and the pass continues.
2. **Hook directories.** A hook directory is imported only when the session has no transcript and is not in the database yet. Directories whose name starts with a dot or an underscore are skipped, so the `_unattributed` directory is no longer stored as a session by `import`. Directories without a `session.yaml` are skipped. Directories whose `session.yaml` says `ide: opencode` are skipped.
3. **The OpenCode database**, as in DSGN-K.

The time of a session's last import is the `updated_at` value of its `session_stats` row.

Before PR #27, `import` ran only the hook-directory importer. That answered several Open Questions of the entry file: `import` can no longer overwrite a transcript-imported session with thinner hook data, and it can no longer count a session's skills a second time. The hook-directory importer itself still reads a skill's name only from the argument key `name` (entry file, QUES-E), but it now runs at most once per session and only for a session without a transcript.

## DSGN-M: Repairing an older database

This section implements PRD-P. It was read from `repair.py`. The tests are `test_repair_removes_seed_and_duplicates_and_keeps_orphans` and `test_repair_renames_slug_projects_in_file_ops` in `tests/python/test_analytics_normalize.py`.

`coworker analytics repair` changes the default database, or the one named with `--db`. It prints one line per figure of its report. It does these steps in order.

1. **Backup.** It writes a full copy of the database beside it, named `<database file name>.bak-<UTC date and time>`. The copy is made through SQLite's backup function, so that changes still held in SQLite's write-ahead file are included.
2. **Removal of rows that are not real sessions.** It deletes the sessions that an old demonstration script wrote (ids starting with `opencode-20` or `claude-20` with a `+08:00` start time) and the knowledge cards made from them, plus one card made from a test fixture. It deletes each OpenCode session that is not in the OpenCode database and started within two minutes of one that is; these are the copies the plugin's hook directories produced. It deletes OpenCode sub-agent sessions stored as sessions of their own. Deleting a session deletes its messages, tool calls, file operations, statistics, summary, and links.
3. **Normalization of what is left.** It rewrites every session's AI tool name, project, and times by the rules of DSGN-I, renames file-operation rows that carry a transcript folder name as their project, rewrites every message, tool-call, and file-operation time that is not in the UTC format, and rewrites tool names.
4. **Forced import.** It runs one import pass (DSGN-L) in which every transcript and every OpenCode session is imported again, whether it changed or not.
5. **Statistics and skills.** It recomputes every session's statistics from the stored rows, and rebuilds the `skills` table from the stored `Skill` calls.

A session whose transcript no longer exists is kept, because the database is then the only record of it. Nothing runs `repair` automatically; it is a command the user runs once. The backup files are not removed by any code at `aee499f`.

## Open Questions

The questions QUES-R to QUES-T are in the [session hooks part](analytics-listener-design-session-hooks.md#open-questions). The identifier QUES-U is not used.

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-V | Should a Claude Code session get a cost? | Open. The transcript importer stores token counts and a cost of 0 for every Claude Code session; only OpenCode sessions have a cost, taken from OpenCode's database. The dashboard labels its cost figure "OpenCode sessions only". Working one out would need a price per model, which no code at `aee499f` holds. | cicidi | no |
| QUES-W | Should the hook-directory importer store message and tool-call times in UTC as PRD-L requires? | Open. It normalizes only the session's start and end time. `repair` rewrites the other times afterwards, but nothing runs `repair` automatically. The effect is limited to sessions that have no transcript. | cicidi | no |
| QUES-X | Should `coworker analytics import` and `coworker analytics once` stay two commands? | Open. Since PR #27 both run the same pass. The dashboard skill still documents `coworker analytics import --files`, an option that does not exist. | cicidi | no |
| QUES-Y | Should the transcript importer store how long a tool call took and the text of a successful result? | Open. At `aee499f` it stores neither; only OpenCode sessions have durations and results. The dashboard's Data health page reports the missing durations as coverage. This is the part of the entry file's QUES-I that PR #27 left open. | cicidi | no |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-I to DSGN-M for PRs #25, #27, and #34, and QUES-V to QUES-Y |
