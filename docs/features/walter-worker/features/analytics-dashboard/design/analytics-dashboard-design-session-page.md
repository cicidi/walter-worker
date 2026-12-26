---
feature: analytics-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Design: Session Page

This is a part of the [design](analytics-dashboard-design.md). It specifies four additions to the Sessions page that the owner asked for on 2026-12-12: the status line fields, an outcome summary with a Regenerate button and offers of reusable methods, a command that resumes a session, and a live state. The requirements are PRD-H to PRD-M in the [PRD](../prd/analytics-dashboard-prd.md). The decisions are ARD-G to ARD-M in the [decision history](../decision-history/analytics-dashboard-decision-history.md). The questions it raised are QUES-K to QUES-S in the entry design's [Open Questions](analytics-dashboard-design.md#open-questions), whose rows give the answers.

All are built. Every clause below first says what exists today and then what the page must do. Facts about the code were read at walter-worker commit `a9ea197`. Facts about recorded data were read from `~/.coworker/analytics/analytics.db` on 2026-12-12; that database held 472 sessions, 321 of them from Claude Code and 149 from OpenCode.

## What exists today

| Addition | What exists at `a9ea197` | What is missing |
|---|---|---|
| Status line fields | The `sessions` and `session_stats` tables hold project, folder, feature, branch, model, start time, duration, turn count, tokens, and cost (`analytics/db.py`). | The tmux session name, effort level, context use, average API time, lines changed, uncommitted changes, last commit, and session name are recorded nowhere. |
| Outcome summary | `coworker knowledge summarize` writes a summary through DeepSeek into the `session_summaries` table (`analytics/knowledge.py`). | The summary has no field for what was done or finished, nothing generates it automatically, and the page offers no button. |
| Resume command | The session id and the folder are recorded for 318 of the 321 Claude Code sessions. | Built since: DSGN-I. |
| Live state | Seven Claude Code hook events are wired to walter-worker scripts (`analytics/hooks/`). | Built since: see the live part, DSGN-CB. At `a9ea197` no script recorded a state. |

## Design

### DSGN-F — Status line fields

The status line is the block of text Claude Code prints under the prompt. Claude Code runs a command the user configures, hands it a JSON document that describes the session on standard input, and prints whatever the command writes. On this machine the command is the owner's script `~/.claude/statusline-command.sh`, which prints four lines. That script is not part of walter-worker: no file under `setup/` or `src/` refers to it at `a9ea197`.

The owner first asked for all fields in the table below. What is built since is in the live part, [DSGN-CX](analytics-dashboard-design-live-sessions.md#dsgn-cx); where this clause differs, that one holds. The middle column says where the status line gets the value. The last column says whether the analytics database already has it.

| Field | Where the status line gets it | In the database today |
|---|---|---|
| Project and folder | The session's working folder and its git root | Yes: `sessions.project`, `sessions.cwd` |
| Feature | The `CLAUDE.local.md` of the folder or its git root | Yes: `sessions.feature` |
| Branch | `git rev-parse` in the folder | Yes: `sessions.branch`, as it was at import |
| Model | The JSON document | Yes: `sessions.model` |
| Start time and elapsed time | The JSON document and a counter file the script keeps | Yes: `sessions.created_at`; duration is filled for 267 of 472 sessions |
| Turns | A counter file the script keeps | Filled for 383 of 472 sessions (`session_stats.turn_count`) |
| Cost | The JSON document, recomputed by the script for models that are not Claude models | Filled for 121 of 472 sessions; the column is an integer (QUES-C) |
| tmux session name | `tmux display-message -p '#S'` | No |
| User and host | The operating system | No |
| Effort level | The JSON document | No |
| Context use | The JSON document, as a share of the model's context window | No |
| Average API time | The JSON document | No |
| Lines changed by Claude | The JSON document | No |
| Uncommitted changes and last commit | `git diff --shortstat` and `git log -1` in the folder | No |
| Session name and id | The JSON document | The id only |

The fields in the lower half exist only while the status line script runs. To show them the dashboard needs a snapshot: one record per session that holds the latest value of every field in the table and the time it was written. The snapshot is replaced each time the status line is drawn, and the last one is kept after the session ends. The page reads a session's fields from its snapshot when one exists and from the database otherwise.

Three rules bound the snapshot. Writing it must not slow the status line or print anything, because Claude Code shows whatever the command prints. A field with no snapshot and no database value is shown as missing, not as zero (PRD-E). An OpenCode session has no status line, so it shows only the fields the database has.

The script that has the data is outside walter-worker, so walter-worker ships the program that stores the snapshot, and the owner's script calls it. The status line recomputes cost with its own price table for models that are not Claude models, so its number can differ from the database's. The page shows the status line's (ARD-CN).

### DSGN-G — Outcome summary

The outcome is written by `analytics/outcome.py` when a session ends ([DSGN-CY](analytics-dashboard-design-live-sessions.md#dsgn-cy)) or when the button of DSGN-H is pressed. The older command is separate and unchanged: `coworker knowledge summarize <session-id>` and `coworker knowledge analyze --since` summarise sessions. They send a prompt to the DeepSeek model `deepseek-v4-flash` at `https://api.deepseek.com`, using the key in the environment variable `DEEPSEEK_API_KEY` (`memory/llm.py`). The prompt holds the session's messages and tool calls, cut to the first 12,000 characters (`MAX_PROMPT_CHARS` in `analytics/knowledge.py`). The model is asked for four values: context to remember, an efficiency tip, memory keywords, and an efficiency score. No hook and no background job runs these two commands. In the database 28 of 472 sessions have a summary, and all 28 carry the same generation time, 2026-07-26T05:51:20Z.

The summary has an outcome (PRD-I, ARD-L): one paragraph of 100 to 200 characters that says what the user asked for, what the session did, what it finished, and what is left. The owner gave the length in Chinese characters (字). The paragraph is short enough to show in a row of the session list, so there is no separate headline. It is written in the language most of the prompts are in (ARD-CP); the length holds for Chinese, and another language gets 50 to 90 words. The length is asked of the model and not enforced: a trial on 2026-12-14 with an invented session gave 89 characters.

The outcome is made from every prompt the user sent and the first sentence of every reply Claude gave, from the start of the session to its end (ARD-K). The owner's reasoning is that a prompt says what was asked and the first sentence of a reply says what was answered, while the rest of a reply explains and supports it. Tool calls and tool results are not sent. This answers QUES-R, the question of how long sessions are summarised.

The outcome has no 12,000-character cut. The older command keeps its cut, which was added in commit `9ad28ac` so that the provider would not reject a long prompt. Of the 472 sessions, 194 are longer than 12,000 characters when messages and tool arguments are counted, so today's cut drops the later part of four sessions in ten. The owner first asked for the whole session to be sent and then withdrew that, because a request that large takes long to answer. The table shows how much text each choice sends, in characters, across the 472 sessions.

| What is sent | Median | 90th percentile | 99th percentile | Largest |
|---|---|---|---|---|
| Prompts and the first sentence of each reply | 263 | 7,273 | 72,420 | 186,726 |
| All messages in full | 945 | 31,506 | 168,026 | 256,566 |
| All messages and tool arguments | 5,556 | 340,151 | 2,492,239 | 13,996,242 |

Four rules follow. Every prompt is sent in full; the largest recorded prompt is 28,899 characters. A reply's first sentence ends at its first full stop, question mark, or exclamation mark, in Chinese or Western punctuation, or at its first line break. Claude often writes several pieces of text in one turn, between tool calls, and each piece counts as a reply, so the short progress notes are sent too and trace what the session did. The input is sent in one request; DeepSeek's [pricing page](https://api-docs.deepseek.com/quick_start/pricing), read on 2026-12-12, lists a context length of 1M tokens, and the largest recorded input is 186,726 characters. An input that does not fit fails with the 502 of DSGN-H. Summarising it in consecutive parts is not built, because the largest input on 2026-12-14, 352,366 characters, is about a third of the limit even at one token per character.

A prompt is what every page counts as one ([design](analytics-dashboard-design.md), the rule in `analytics/prompts.py`): a command with a request is sent as it was typed, and notices, the summary after a compaction, and settings such as `/model` are left out. Keys, tokens, and passwords of known forms are taken out of the text before it is sent (`redact.py`).

One property of the owner's sessions matters here. The owner's global instructions make Claude open each answer by restating the prompt, so the first piece of a turn repeats the question and the later pieces carry the answer. This was seen in session `b433a4a3`. Counting each piece as a reply is what keeps the answers in the input.

The outcome is stored with the session's existing summary, together with the time it was generated and the model that wrote it. The four existing values stay, and writing either half of the row leaves the other. A session with no outcome shows "No summary yet" and the Regenerate button (DSGN-H); it never shows an empty outcome as if the session did nothing.

The model is `deepseek-flash`, which is the name DeepSeek gives its newest Flash model, V4.1 on 2026-12-14. The owner chose it (ARD-CP). The memory platform's own calls still use `deepseek-v4-flash`. Two real sessions summarised with it on 2026-12-14 took about four seconds each and gave a Chinese paragraph and one offer each.

### DSGN-H — Regenerate

The page shows a Regenerate button beside a session's summary (PRD-J, ARD-H). Pressing it sends `POST /api/sessions/{id}/summary`; `GET` on the same address returns the stored summary, or null. A session without a summary has the same button with the label "Write a summary". This is a write action, so it follows the write interface's rule in the entry design's DSGN-D: a request without the header `X-Coworker-Dashboard: 1` is refused with 403.

| Case | Result |
|---|---|
| DeepSeek answers and the answer can be read | The stored summary is replaced and the new one is returned |
| The session id is unknown, or the session holds no prompt | 404; nothing is stored |
| `DEEPSEEK_API_KEY` is not set for the server | 503 with a message that names the missing key; nothing is stored |
| DeepSeek fails, times out, or returns an answer that cannot be read | 502; the stored summary is unchanged |
| A regeneration of the same session is still running | 409; the running one continues |

The old summary is not kept; the owner chose overwrite (ARD-H). While a request runs the button is disabled and says so. After it finishes the page shows the new summary with its generation time and model.

Each press sends the session's text to DeepSeek, a service outside the machine, and costs one model call. Only DeepSeek is asked. The command-line path goes on to Gemini when DeepSeek fails; this one does not, because the owner named DeepSeek (PRD-J). DeepSeek's pricing page lists input for its Flash model at $0.15 to $0.30 per million tokens, depending on the hour. The largest recorded input is 186,726 characters (DSGN-G), so even at one token per character one press costs at most about $0.06 of input. The page's table was read by column order, so the assignment of those figures to the Flash model is an inference.

The function behind the command, `summarize_session`, also stores any knowledge cards the model returns. Regenerate does not (QUES-M).

### DSGN-I — Resume command

For a Claude Code session whose transcript and folder still exist, the page shows this text and a Copy button (PRD-K, ARD-I). It is built (IMPL-E):

```
cd '<folder>' && claude --resume <session-id>
```

`claude --resume <session-id>` is Claude Code's own option; `claude --help` on this machine lists it as "Resume a conversation by session ID" (checked 2026-12-12). The command changes folder first because Claude Code keeps each session's transcript under `~/.claude/projects/` in a directory named after the folder the session ran in, with every character but letters and digits written as `-`.

The folder is found from the place of the transcript, not from `sessions.cwd`. Checkouts were moved into worktree folders and their transcripts with them, so the recorded folder is often an old one: on 2026-12-14, of the 105 recorded Claude Code sessions that had a transcript, 67 had a recorded folder that did not match it. The name of the directory is turned back into a folder by looking at which folders exist, because `a-b` can stand for `a/b`, `a-b`, or `a.b`. When two folders fit, the first in the order of the alphabet is taken. When a transcript has copies, the newest counts. Whether `claude --resume <id>` finds a session when it is run from a different folder is UNKNOWN; it was not tested.

Four rules apply. The page only builds the text and never runs it (ARD-I). A folder name that holds anything a shell could read as more than a name is quoted, so it cannot add a second command. The text is always shown so that it can be selected by hand, because browsers give a page the clipboard only on a secure origin, and the dashboard reached at a LAN address over plain HTTP is not one; there the button falls back to the browser's older copy command. When the transcript or the folder no longer exists, the page gives that reason instead of a command that would fail.

The command stands in the opened row of a session, on every page that lists sessions. A row of the Session history also has a button that copies it. A session that still runs has no button in its row, because its tmux place is there to go to.

An OpenCode session has a command too:

```
cd '<folder>' && opencode -s <session-id>
```

| Case | What the page shows |
|---|---|
| OpenCode holds the session and its folder exists | The command above |
| OpenCode holds it and the folder is gone | `opencode -s <session-id>` alone, and a note that the folder no longer exists |
| OpenCode no longer holds it, or is not installed | The reason instead of a command |

`opencode --help` lists `-s` as "session id to continue" (version 1.19.5, 2026-12-14). On a copy of its database it opened a session from its own folder and from another one, and one whose folder was gone; for an unknown id it ends with "Session not found". What its tools do in a session whose folder is gone is UNKNOWN. The page reads only the ids, from `~/.local/share/opencode/opencode.db`. On 2026-12-14 that held all 154 recorded OpenCode sessions, and the folder of 54 of them still existed.

A session from any other tool shows no command.

### DSGN-J — Live state

The state is built. How it is decided now is in the part [live sessions](analytics-dashboard-design-live-sessions.md), DSGN-CB and DSGN-CC. The table and the limits below are the proposal it was built from; where they differ, the live part holds.

Claude Code gives no state value to read: the JSON document it hands the status line has no such field among those the owner's script reads. It does run hook commands at the moments a state changes, and seven of those events already call walter-worker scripts (`~/.claude/settings.json`, read 2026-12-12). The state is therefore derived from the most recent event (PRD-L, ARD-J).

| Event | Meaning | State after it |
|---|---|---|
| `SessionStart` | The session opened | idle |
| `UserPromptSubmit` | The user sent a prompt | working |
| `PreToolUse`, `PostToolUse` | Claude is about to run a tool, or just ran one | working |
| `Notification`, while working | Claude needs the user, for example to allow a tool | waiting |
| `Notification`, while idle | A reminder that Claude is still at the prompt | idle (unchanged) |
| `Stop` | Claude finished its turn | idle |
| `SessionEnd` | The session closed | ended |

Each event replaces a small state record for the session: the state, the time the state began, the time of the last event, the tmux session name, and the folder. The page shows the state, how long the session has been in it, and the tmux session name, so the user can tell which terminal to go to.

The state has three known limits. First, no event fires when a terminal is killed or the machine restarts, so a record can say "working" for ever. A record whose last event is older than a limit is shown as "unknown" with its age; the limit, and how often the page asks for fresh states, were open then and are answered (QUES-O). Second, after the user allows a tool, no event fires until the tool finishes, so a long tool run can still show "waiting". This is an inference from the order of the events and was not measured. Third, an OpenCode session fires no Claude Code hook, so it shows no state.

The existing `closed_at` value must not be used as the state. The `Stop` script writes the `closed` time at the end of every turn, not at the end of the session (`analytics/hooks/on-stop.sh`), so a running session already has one; session `b433a4a3` had a `closed_at` of 2026-12-13T01:59:57Z while it was still in use.

Writing the state record follows the rule the existing hook scripts state for themselves: a hook never fails and never prints, so it cannot get in the way of the session.

### DSGN-K — Placement on the page

| Place | What is added |
|---|---|
| A row of the session list | The live state, the tmux session name, the outcome under the opening prompt, and the Copy button for the resume command |
| A row of the Live page | The figures of the status line (DSGN-CX) |
| The top of an opened session | The outcome summary with its generation time, model, and the Regenerate button, then any offers (DSGN-L), then the resume command as text |
| Below that | The existing timeline, unchanged |

### DSGN-L — Offers of reusable methods

A session often contains a method worth using again, such as a sequence of steps that solved a problem likely to return. The summary lists each such method as an offer (PRD-M, ARD-M). An offer has a short name and one sentence that says what the method is, written as a question to the user. An example is: "This session also worked out how to check a login without printing the password. Keep it as a skill?"

Three rules apply. A session with nothing worth keeping shows no offer, and the model is told that no offer is a valid answer, so that it does not invent one. Offers are made from the same input as the outcome (DSGN-G). That input leaves out tool calls and the body of each reply, where the steps of a method usually are, so an offer can name a method that the prompts and first sentences mention but may miss one that they do not. Offers are stored with the summary and are replaced when it is regenerated (DSGN-H).

Each offer has a button, "Keep as a skill". It sends `POST /api/sessions/{id}/offers?name=<name>`, which puts the method with the candidate skills in `~/.coworker/pending/skills/`, where those of the memory loop wait too (ARD-CP). There it is approved or rejected on the Evolution page like any other. Nothing is active before that, and ignoring an offer does nothing. The offer then says what became of it: that it waits, or that it was approved, rejected, or expired.

The model also writes a statement that says what the method does and when to use it. That statement is the description of the candidate, because the question on the page would not do for one. It is asked for in Simplified Chinese whatever the language of the prompts, because the owner reads it on the Evolution page (memory-platform ARD-T). Four cases are kept apart. A second press changes nothing. An offer that is not in the stored summary gives 404. A candidate of the same name from another session is not replaced and gives 409. The daily limit on automatic candidates does not apply, because here the user asks. The name becomes the name of a file, so every character but letters, digits, spaces, `_`, and `-` is taken out of it.

## Differences from the entry design

The entry design was read from the code at `a0f4ce0`. Three of its statements no longer match `a9ea197`, and this part relies on the newer facts. The entry says there is no login; the server now applies HTTP Basic Auth to every request, WebSocket included, when `COWORKER_DASHBOARD_PASSWORD` is set (`BasicAuthMiddleware` in `dashboard/app.py`), and the command refuses to listen beyond the loopback address without a password (`cli_analytics.py`). The entry cites `dashboard.js`; the front end now lives in `dashboard/static/app/`. The entry listed an older endpoint as the session list; the page's list is `/api/v2/sessions`, and the older one is removed (ARD-DL). This part does not correct the entry. Whether to refresh it is QUES-P.

## Terms

| Term | Meaning |
|---|---|
| Status line | The text Claude Code prints under the prompt, produced by a command the user configures |
| Hook | A command Claude Code runs when a named event happens in a session, such as `Stop` when a turn ends |
| tmux | A terminal program that keeps several named terminal sessions running in one window |
| Snapshot | One record per session with the latest value of each status line field |
| DeepSeek | The company whose language model walter-worker calls to write summaries |
| Turn | One prompt from the user and everything Claude does before it stops and waits again |
| Secure origin | A page address that browsers trust for sensitive features: HTTPS, or the machine's own `localhost` |
| Git worktree | A second working folder of the same git repository, on its own branch |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with DSGN-F to DSGN-L for the Sessions page additions (ARD-G to ARD-M) |
| 0.2 | 2026-12-13 | Linked the part on live sessions |
| 0.3 | 2026-12-14 | DSGN-I described as built; the folder comes from the transcript, not from the database |
| 0.4 | 2026-12-14 | DSGN-G, DSGN-H, and DSGN-L described as built; DSGN-K shows the outcome in the row, since ARD-L leaves no headline |
| 0.5 | 2026-12-14 | DSGN-G uses the one prompt rule of all pages |
| 0.6 | 2026-12-14 | DSGN-F to DSGN-H, DSGN-K, and DSGN-L follow the owner's answers (ARD-CN, ARD-CP) |
| 0.7 | 2026-12-14 | DSGN-I: the command of an OpenCode session |
| 0.8 | 2026-12-25 | The older session-list endpoint is removed (ARD-DL) |
| 0.9 | 2026-12-25 | DSGN-L: the statement of an offer is asked for in Chinese (memory-platform ARD-T) |
