---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Web Dashboard — Design: an opened session

This is a part of the [session history design](web-dashboard-design-session-history.md). It specifies what the owner asked for on 2026-12-12 for a session on the list: an outcome summary with a Regenerate button and offers of reusable methods, and a command that resumes a session. The requirements are in the [PRD](../prd/web-dashboard-prd-session-history.md). The questions it raised are in the [open questions](web-dashboard-design-session-history.md#open-questions), whose rows give the answers. The status line's figures and the live state, asked for on the same day, are in the [live sessions design](web-dashboard-design-live-sessions.md) (DSGN-F, DSGN-J).

All of them are built. Every clause below first says what exists today and then what the page must do. Facts about the code were read at walter-worker commit `a9ea197`. Facts about recorded data were read from `~/.coworker/analytics/analytics.db` on 2026-12-12; that database held 472 sessions, 321 of them from Claude Code and 149 from OpenCode.

## What exists today

| Addition | What exists at `a9ea197` | What is missing |
|---|---|---|
| Status line fields | The `sessions` and `session_stats` tables hold project, folder, feature, branch, model, start time, duration, turn count, tokens, and cost (`analytics/db.py`). | The tmux session name, effort level, context use, average API time, lines changed, uncommitted changes, last commit, and session name are recorded nowhere. |
| Outcome summary | `ww knowledge summarize` writes a summary through DeepSeek into the `session_summaries` table (`analytics/knowledge.py`). | The summary has no field for what was done or finished, nothing generates it automatically, and the page offers no button. |
| Resume command | The session id and the folder are recorded for 318 of the 321 Claude Code sessions. | Built since: DSGN-I. |
| Live state | Seven Claude Code hook events are wired to walter-worker scripts (`analytics/hooks/`). | Built since: see the live part, DSGN-CB. At `a9ea197` no script recorded a state. |

## Design

### DSGN-G — Outcome summary

The outcome is written by `analytics/outcome.py` when a session ends ([DSGN-CY](#dsgn-cy)) or when the button of DSGN-H is pressed. The older commands `ww knowledge summarize` and `ww knowledge analyze` are separate; what they read, send and store is in [memory-platform](../../../../memory-platform/design/memory-platform-design-session-knowledge.md). No hook and no background job runs them. The notes they store (what to remember, a tip, the words to search for) are shown below the outcome on the session's page, in the browser and in the terminal, and Data health has a row for them, "Session notes", next to "Session summary". In the database 28 of 472 sessions have a summary, and all 28 carry the same generation time, 2026-07-26T05:51:20Z.

The summary has an outcome (PRD-I, ARD-L): one paragraph of 100 to 200 characters that says what the user asked for, what the session did, what it finished, and what is left. The owner gave the length in Chinese characters (字). The paragraph is short enough to show in a row of the session list, so there is no separate headline. It is written in the language of `output.language`, or in the one most of the prompts are in when that is empty (ARD-CP, core-cli DSGN-K); the length holds for Chinese, and another language gets 50 to 90 words. The model is asked for this length, but the length is not enforced: a trial on 2026-12-14 with an invented session gave 89 characters.

The outcome is made from every prompt the user sent and the first sentence of every reply Claude gave, from the start of the session to its end (ARD-K). The owner's reasoning is that a prompt says what was asked and the first sentence of a reply says what was answered, while the rest of a reply explains and supports it. Tool calls and tool results are not sent. This answers QUES-R, the question of how long sessions are summarised.

The outcome has no 12,000-character cut. The older command keeps its cut, which was added in commit `9ad28ac` so that the provider would not reject a long prompt. Of the 472 sessions, 194 are longer than 12,000 characters when messages and tool arguments are counted, so today's cut drops the later part of four sessions in ten. The owner first asked for the whole session to be sent and then withdrew that, because a request that large takes long to answer. The table shows how much text each choice sends, in characters, across the 472 sessions.

| What is sent | Median | 90th percentile | 99th percentile | Largest |
|---|---|---|---|---|
| Prompts and the first sentence of each reply | 263 | 7,273 | 72,420 | 186,726 |
| All messages in full | 945 | 31,506 | 168,026 | 256,566 |
| All messages and tool arguments | 5,556 | 340,151 | 2,492,239 | 13,996,242 |

Four rules follow. Every prompt is sent in full; the largest recorded prompt is 28,899 characters. A reply's first sentence ends at its first full stop, question mark, or exclamation mark, in Chinese or Western punctuation, or at its first line break. Claude often writes several pieces of text in one turn, between tool calls, and each piece counts as a reply. The short progress notes are therefore sent too, and they trace what the session did. The input is sent in one request; DeepSeek's [pricing page](https://api-docs.deepseek.com/quick_start/pricing), read on 2026-12-12, lists a context length of 1M tokens, and the largest recorded input is 186,726 characters. An input that does not fit fails with the 502 of DSGN-H. Summarising it in consecutive parts is not built, because the largest input on 2026-12-14, 352,366 characters, is about a third of the limit even at one token per character.

What counts as a prompt is the same as on every page ([design](web-dashboard-design.md), the rule in `analytics/prompts.py`): a command with a request is sent as it was typed, and notices, the summary after a compaction, and settings such as `/model` are left out. Keys, tokens, and passwords of known forms are taken out of the text before it is sent (`redact.py`).

One property of the owner's sessions matters here. The owner's global instructions make Claude open each answer by restating the prompt, so the first piece of a turn repeats the question and the later pieces carry the answer. This was seen in session `b433a4a3`. Counting each piece as a reply is what keeps the answers in the input.

The outcome is stored with the session's existing summary, together with the generation time, the model and a hash of the input sent to the model. The four existing values stay, and writing either half of the row leaves the other unchanged. A session with no outcome shows "No summary yet" and the Regenerate button (DSGN-H). An outcome with no stored input hash uses the generation time to check for new messages until it is regenerated.

The model is Claude Haiku; DeepSeek or Gemini is asked only when the user allowed that model as a fallback ([memory-platform DSGN-H](../../../../memory-platform/design/memory-platform-design.md)). Before that, the model was `deepseek-flash`, the name DeepSeek gave its newest Flash model, which was V4.1 on 2026-12-14 (ARD-CP). Two real sessions summarised with it on 2026-12-14 took about four seconds each and gave a Chinese paragraph and one offer each.

This clause covers PRD-FZ.

The timeline marks the tool calls that a sub-agent made (PRD-FE).

### DSGN-H — Regenerate

The page shows a Regenerate button beside a session's summary (PRD-J, ARD-H). Pressing it sends `POST /api/sessions/{id}/summary`; `GET` on the same address returns the stored summary, or null. A session without a summary has the same button with the label "Write a summary". This is a write action, so it follows the write interface's rule in the entry design's DSGN-D: a request without the header `X-Coworker-Dashboard: 1` is refused with 403.

| Case | Result |
|---|---|
| The model answers and the answer can be read, subject to the concurrent update below | The stored summary is replaced and the new one is returned |
| Another process saves a summary while the model runs, its input differs from the previously stored input, and this answer covers neither the saved input nor the current input | The stored summary is returned. This can happen even if this answer covers more messages than the stored summary, because the input hashes establish equality and the session may have changed again. The current input is still due for summarization if it differs from what was saved |
| The session id is unknown, or the session holds no prompt | 404; nothing is stored |
| No model may be asked: there is no `claude` command and no allowed cloud model with its key, or Haiku does not answer and no cloud model is allowed | 503 with a message that says which; nothing is stored |
| The model fails, times out, or returns an answer that cannot be read | 502; the stored summary is unchanged |
| A regeneration of the same session is still running | 409; the running one continues |

On replacement, only the new summary is kept (ARD-H). While a request runs the button is disabled and says so. After a successful request the page shows the returned summary with its generation time and model.

Each press costs one model call. The model gets the seconds of `llm.timeout`, but 300 at most, so that a high setting does not hold the request for an hour. The model is chosen as above: Claude Haiku, and a cloud model such as DeepSeek only when the user allowed it.

The function behind the command, `summarize_session`, also stores any knowledge cards the model returns. Regenerate does not (QUES-M).

<a id="dsgn-i"></a>

### DSGN-I — Resume command

For a Claude Code session whose transcript and folder still exist, the page shows this text and a Copy button (PRD-K, ARD-I). It is built (IMPL-E):

```
cd '<folder>' && claude --resume <session-id>
```

`claude --resume <session-id>` is Claude Code's own option; `claude --help` on this machine lists it as "Resume a conversation by session ID" (checked 2026-12-12). The command changes folder first because Claude Code keeps each session's transcript under `~/.claude/projects/` in a directory named after the folder the session ran in, with every character but letters and digits written as `-`.

The folder is found from the place of the transcript, not from `sessions.cwd`. Checkouts were moved into worktree folders and their transcripts with them, so the recorded folder is often an old one: on 2026-12-14, of the 105 recorded Claude Code sessions that had a transcript, 67 had a recorded folder that did not match it. The name of the directory is turned back into a folder by looking at which folders exist, because `a-b` can stand for `a/b`, `a-b`, or `a.b`. When two folders fit, the first in alphabetical order is taken. When a transcript has copies, the newest one is used. Whether `claude --resume <id>` finds a session when it is run from a different folder is UNKNOWN; it was not tested.

Four rules apply. The page only builds the text and never runs it (ARD-I). A folder name that holds anything a shell could read as more than a name is quoted, so it cannot add a second command. The text is always shown so that it can be selected by hand, because browsers give a page the clipboard only on a secure origin, and the dashboard reached at a LAN address over plain HTTP is not one; there the button falls back to the browser's older copy command. When the transcript or the folder no longer exists, the page gives that reason instead of a command that would fail.

The command is shown in the opened row of a session, on every page that lists sessions. A row of the Session history also has a button that copies it. A session that still runs has no button in its row, because the user can go to its place in tmux.

An OpenCode session has a command too:

```
cd '<folder>' && opencode -s <session-id>
```

| Case | What the page shows |
|---|---|
| OpenCode holds the session and its folder exists | The command above |
| OpenCode holds it and the folder is gone | `opencode -s <session-id>` alone, and a note that the folder no longer exists |
| OpenCode no longer holds it, or is not installed | The reason instead of a command |

`opencode --help` lists `-s` as "session id to continue" (version 1.19.5, 2026-12-14). On a copy of OpenCode's database, the command opened a session from the session's own folder and from another one, and also a session whose folder was gone. For an unknown id it ends with "Session not found". What its tools do in a session whose folder is gone is UNKNOWN. The page reads only the ids, from `~/.local/share/opencode/opencode.db`. On 2026-12-14 that held all 154 recorded OpenCode sessions, and the folder of 54 of them still existed.

A session of Codex follows the same three cases with `codex resume <session-id>`. Codex holds a session when its file is there ([analytics listener](../../../../analytics-listener/design/analytics-listener-design.md), DSGN-G). On 2026-12-28 `codex exec resume` of version 0.154.0 went on with a session from another folder and after its own folder was gone; `codex resume`, which opens the window, was not tried.

A session from any other tool shows no command.

This clause covers PRD-EZ.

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

Each offer has a button, "Keep as a skill". It sends `POST /api/sessions/{id}/offers?name=<name>`, which puts the method with the candidate skills in `~/.ww/pending/skills/`, where those of the memory loop wait too (ARD-CP). There it is approved or rejected on the Evolution page like any other. Nothing is active before that, and ignoring an offer does nothing. The offer then says what became of it: that it waits, or that it was approved, rejected, or expired.

The model also writes a statement that says what the method does and when to use it. That statement is the description of the candidate, because the question on the page would not work as a description. It is asked for in the language of the outcome (memory-platform ARD-Y). Four cases are kept apart. A second press changes nothing. An offer that is not in the stored summary gives 404. A candidate of the same name from another session is not replaced and gives 409. The daily limit on automatic candidates does not apply, because here the user asks. The name becomes the name of a file, so every character but the letters a to z, digits, spaces and `-` is taken out of it (core-cli PRD-AG). The model is asked for an English name. A name in another script gets eight characters computed from it, so that two such names stay distinct.

<a id="dsgn-cy"></a>

### DSGN-CY — The summary is written when a session ends

The `SessionEnd` hook starts one process in the background that outlives the terminal. After it has imported the chat, it runs `ww analytics summarize-session`, which writes the outcome and the offers of DSGN-G and DSGN-L. The user waits for nothing. `~/.ww/logs/summaries.log` gets one line for each session. It says that the session was summarised and by which model, that there was nothing to summarise, or why the summary failed. The line never holds text of the session.

| Case | What happens |
|---|---|
| A session with prompts ends | It is summarised |
| It was resumed and ends again | It is summarised again when the current input hash differs from the stored hash. Older outcomes without a hash use their generation time. If the input changes while the model runs, the new messages remain due |
| Nobody wrote in it | Nothing is sent |
| No model may be asked, or the model fails | The stored summary stays, the log says so, and the button of DSGN-H is still there. For a killed session, the end of the next session tries again, within the 48 hours |
| The terminal was killed, so no hook ran | The end of the next session finds it and summarises it: a session of the last 48 hours whose process is gone, at most three at a time |

Whether the process of a session is gone is known from the record its `SessionStart` hook made. Without that record nothing is assumed, and the session is summarised only on request. Older sessions are not summarised by themselves, because hundreds would be sent at once.

What is sent is the same as in DSGN-G: the prompts and the first sentence of each reply, without known forms of keys and passwords. It goes to the model chosen as above. This implements the part of PRD-I that says when the summary is written.

## Differences from the dashboard design

The entry design was read from the code at `a0f4ce0`. Three of its statements no longer match `a9ea197`, and this part relies on the newer facts. The entry says there is no login; the server now applies HTTP Basic Auth to every request, WebSocket included, when `WW_DASHBOARD_PASSWORD` is set (`BasicAuthMiddleware` in `dashboard/app.py`), and the command refuses to listen beyond the loopback address without a password (`cli_analytics.py`). The entry cites `dashboard.js`; the front end now lives in `dashboard/static/app/`. The entry listed an older endpoint as the session list; the page's list is `/api/v2/sessions`, and the older one is removed (ARD-DL). This part does not correct the entry. Whether to refresh it is QUES-P.

## Terms

| Term | Meaning |
|---|---|
| Status line | The text Claude Code prints under the prompt, produced by a command the user configures |
| Hook | A command Claude Code runs when a named event happens in a session, such as `Stop` when a turn ends |
| tmux | A terminal program that keeps several named terminal sessions running in one window |
| Snapshot | One record per session with the latest value of each status line field |
| DeepSeek | The company whose language model writes summaries only when the user allowed it as a fallback for Claude Haiku (DSGN-G) |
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
| 0.10 | 2026-12-25 | DSGN-G, DSGN-H: the summary asks Claude Haiku (memory-platform ARD-J); the older commands are described in memory-platform |
| 0.11 | 2026-12-26 | Moved from the part on the session page of the analytics-dashboard design (ARD-DO); DSGN-CY came from the part on live sessions, and DSGN-F and DSGN-J went to live-sessions |
| 0.12 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.13 | 2026-12-26 | The clauses name the new requirements PRD-EZ, PRD-FZ |
| 0.14 | 2026-12-26 | DSGN-H, DSGN-CY: Claude Haiku first, as built |
| 0.15 | 2026-12-26 | DSGN-L: the name of a kept offer follows core-cli PRD-AG |
| 0.15.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.15.2 | 2026-12-27 | Terms: DeepSeek is a fallback the user has to allow, as DSGN-G says |
| 0.16.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.17.0 | 2026-12-28 | DSGN-I: the command of a Codex session |
| 0.18.0 | 2026-12-27 | DSGN-G: the notes are shown; the language is a setting |
| 0.19.0 | 2026-12-28 | DSGN-H: a request waits for the model five minutes at most (cicidi/walter-worker#301) |
| 0.20.0 | 2027-01-02 | DSGN-G, DSGN-H and DSGN-CY describe summary input coverage, concurrent writes and retry behavior (#446). |
| 0.20.1 | 2027-01-02 | DSGN-H specifies how Regenerate handles a concurrent save of the same input (#446). |
