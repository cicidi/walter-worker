---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Design: sessions of OpenCode on the Live page

A part of the [web dashboard design](web-dashboard-design.md). This is a part of the [live sessions design](web-dashboard-design-live-sessions.md). It meets the [PRD part on OpenCode](../prd/web-dashboard-prd-live-opencode.md). It is built. The plugin's part is in `.opencode/coworker-analytics/live.ts` and `door.ts`, the script in `src/ww/analytics/hooks/on-opencode.sh`, and the dashboard's part in `src/ww/dashboard/opencode_asks.py`.

## Problem Statement

Before this, a session of OpenCode wrote no state record, so the Live page did not know it. Its hooks were kept from writing one, because its messages and tool calls come from its own database ([analytics-listener](../../../../analytics-listener/design/analytics-listener-design.md) QUES-S). That database does not tell whether a session waits for a permission.

## Solution

The plugin of walter-worker runs inside OpenCode and hears of every event there ([walter-worker DSGN-N](../../../../walter-worker/design/walter-worker-design-other-agents.md)). It writes the same state record as the other agents. When OpenCode runs in a tmux window, the plugin also opens a **door**: a Unix socket, which is a file through which programs of one machine talk to each other. Through the door the dashboard asks which permission a session waits for, and sends "allow once" or "reject". The screen is not read and no key is pressed.

## Terms

| Term | Meaning |
|---|---|
| Request | One permission that OpenCode asks the user for. It has an id of its own, `per_…` |
| Call | One use of a tool by the model |
| Main session | The session the user talks to. A subagent is a session with a parent; the main session is the one at the top |
| Card's sessions | The main session and its subagents |
| Door | The socket the plugin listens on for the dashboard |
| Window | One OpenCode started with its screen in a terminal, as opposed to `opencode serve` and `opencode run` |

## Design

<a id="dsgn-eh"></a>

### DSGN-EH — The state of a session

This covers PRD-GG and PRD-GL. The plugin hands each event to a small script, which writes the record with `record_state` of `common.sh`, the function the other agents use. So the record has the same fields and the page reads it in the same way.

| Event in OpenCode 1.19.5 | State after it | What else it gives |
|---|---|---|
| `chat.message`, for the main session | Unchanged | The prompt. It is kept until the turn starts |
| `session.status` with `busy` or `retry`, for the main session | working | Nothing. `retry` comes when the model service does not answer |
| `tool.execute.before`, for the main session or a subagent | working | The tool and what the call is for: the path, the pattern, the address or the description, never the command |
| `permission.asked`, `question.asked` | waiting | The tool that asks; for a question its text |
| `permission.replied`, `question.replied`, `question.rejected` | working when nothing else is open in the card's sessions, otherwise waiting | Nothing |
| `session.idle` or `session.status` with `idle`, for the main session | idle, ready, or waiting when the reply ended with a question (DSGN-CC, DSGN-CD). Both come at the end of a turn; the second changes nothing | The end of the reply |
| `session.deleted` | ended | Nothing |

The answer in the terminal and the answer from the card give the same event, so the record is right after both. After Esc, OpenCode sends `permission.replied` with `reject` and then `session.idle`. When it is closed in the middle of a request, only `session.idle` comes. A request can also go away without any event of its own, when its call is interrupted. So the idle, the error and the deletion of a session end its open requests and its kept calls, for a subagent as well.

A message alone does not mean that a turn runs: another plugin can add one with `noReply`, and then no `session.status` follows. So only `session.status` sets the state to working at the start of a turn.

The scripts of one OpenCode run one after another in the order of the events, and OpenCode waits for none of them. One run took about 14 ms on 2026-12-28 (ten runs on the owner's machine). A script is stopped after 5 seconds. While scripts wait, a new tool call of a session takes the place of its older one, so the row stays short; a count can then be too low. While support for OpenCode is off, no script is started. When the plugin finds that it was switched off, it writes ended once for each session it had written.

`on-session-start.sh` runs only at the first request to the model, when the session already works. For OpenCode it therefore does not set the state to idle.

The numbers of prompts and tool calls are those of the database plus those since the last turn ended. The database takes in OpenCode's sessions at the next import, so the numbers can be too low until then.

### DSGN-EI — Which sessions have a card, and when it ends

This covers PRD-GH and PRD-GI.

- **A new window** has no card. OpenCode makes the session at the first prompt, and the card comes with it. A session opened again with `opencode -s <id>` sends no event before its next prompt; until then its old card stays.
- **A subagent** has no card. Its tools and its requests count in the card of the main session. When OpenCode does not say which session is the main one, the event is left out.
- **`opencode run`** has no card. It is made for scripts, and OpenCode rejects every permission in it by itself. The background calls of walter-worker use `opencode run --pure`, which loads no plugin at all.
- **Several sessions in one window.** `/new` and the list of sessions leave a session without an event, and it goes on: a session that was left while it waited still waited. So a session that works or waits keeps its card. A session at rest is written as ended when another session of the same window gets a prompt, because no window shows it any more. Its next prompt opens the card again.
- **`opencode serve`, `opencode web` and `opencode acp`** (for an editor) can have many windows or none. There no session is ended because another one gets a prompt, and no tmux name is written, because the process is not in the window.

**How the start is known.** The plugin reads `process.argv`. In a window the plugin runs in a second thread, whose `argv` ends in `/tui/worker.js`. This was so for `opencode`, `opencode -c`, `opencode <folder>` and `opencode --port`. Otherwise the first word tells `serve`, `web` or `acp`. Everything else, `run` included, gets no card and no door. With an option before the word, such as `--log-level ERROR serve`, there is no card either.

**Two known limits.** When the user goes to another session through the list and types nothing, the cards show the picture before the switch, because no event comes. With `serve` and `web` an idle session keeps its card until the process ends or 48 hours have passed (ARD-CA).

**The end.** The record of the process is written at each prompt, and with the first record of a session, in the form Codex uses: its number and its start time. The page looks whether that process still runs. When it does not, the card says ended, also when the last event came a moment before. This one rule covers `/exit`, a closed window and `kill -9`. No event is needed for it, and `kill -9` sends none.

The record of the process goes into `~/.ww/analytics/sessions/<id>/process`. That folder gets no `session.yaml`, so the importer passes it over and no session is counted twice.

### DSGN-EJ — The door

This covers the way of an answer for PRD-GJ, and PRD-GL.

**When it is open.** The plugin opens the door when it is loaded, and only when all of this holds; otherwise there is none:

- OpenCode is a window (DSGN-EI), and it stands in a tmux pane: `TMUX_PANE` is set, and the terminal of that pane is the one the process runs in. The variable alone is not enough, because a terminal program started from tmux hands it on (ARD-EC).
- The version of OpenCode that runs is on the list of versions that were tried. Today that is 1.19.5. The plugin asks OpenCode for it (`GET /global/health`).
- The folder and the socket are in order, as below.

**The folder.** The socket stands in `~/.ww/opencode/`. The plugin makes the folder when it is missing. It then checks that it is a real folder and no link, that it belongs to this user, sets its rights to 0700 and reads them back. A folder that was there before keeps its rights otherwise. The socket gets the rights 0600 after it was opened. Its name is the number of the process and a random part. Sockets of this user whose process no longer runs are removed when a plugin starts.

When `listen` fails, for whatever reason, there is no door, and no other folder is tried. One reason is the length of the path. It may have 107 bytes on Linux and 103 on macOS, and one Chinese character takes three of them.

**What the dashboard checks.** The state record holds the name of the socket and no path. When there is no door, it holds the reason in that place, and the card shows it. The dashboard takes the name only when it has the form above with the number of the recorded process. It looks for the socket in that folder alone and checks folder and socket in the same way, without following a link. On Linux it also asks the system which process is behind the socket (`SO_PEERCRED`), and it must be the recorded one.

**What is said.** One connection carries one line of JSON and one line back. Each line carries the number of its form.

| Asked | Answered |
|---|---|
| Which requests are open in this main session and its subagents? | The requests as OpenCode sent them, in their order, each with the tool of its call; for a `bash` call also its arguments, and for a subagent's request the subagent's name |
| Reply to the request with this id in this main session: `once` or `reject` | Done, or why not |

Nothing else is taken: no `always`, no text, no prompt, no other field. A line of more than 4 kB, a line that is no JSON, an unknown field, an unknown form and a request of another session are refused with a reason. A guest that has not sent a whole line is sent away after 2 seconds; once the whole line has come, the desk has 10 seconds to answer (the same as `REPLY_S` in `opencode_asks.py`), and when it does not, the connection ends and the dashboard reports the answer as unknown. At most 8 are open at a time. The switch `opencode.enabled` is read for each line, so an answer is refused as soon as the support is off.

**How the plugin replies.** It keeps the open requests from the events `permission.asked` and `permission.replied`; the first carries the whole request. For a reply it builds the body itself and uses the client's named call for it (`postSessionIdPermissionsPermissionId`), with the session and the id of the request. OpenCode checks only that the session exists, and then goes by the id of the request alone (source, `handlers/session.ts`). That the request belongs to the card's sessions is therefore checked by the plugin itself, before the call. It says "done" only when OpenCode answered `true`. An answer with the status 200 is not enough, because OpenCode answers a path it does not know with its web page and 200. No port is opened and no login is needed.

An id is used once. OpenCode takes a request off its list before it goes on, and a second or a late answer gets `404`. What OpenCode writes into a request does not change under its id, so the card and the answer speak of the same command or edit. Only the arguments of a `bash` call could still be changed, by another plugin. They are part of the mark, and the dashboard asks the door again right before it sends the answer, as DSGN-DH does with the screen.

**A failure stays in here.** When a plugin throws while it is loaded, OpenCode leaves the whole plugin out and says so only in its log. The edit gate and the PR mode would then be gone. So the state and the door stand in files of their own, `live.ts` and `door.ts`, which it loads. `index.ts` loads it with `import()` after its own hooks are set up, catches every error, and goes on without it. It does not wait for it, because a file that never finishes loading would hold up the plugin and with it the start of OpenCode. What happens before it is loaded is left out. The question about the version is not waited for either. Each callback of `live.ts` catches its own errors too, because an error in a timer ended `opencode run` when it was tried. The plugin also works when the state script is missing.

**Two versions of walter-worker.** After an update a running OpenCode keeps the old plugin, while the scripts and the dashboard are new. It has to be started again before its card takes answers. A record without a door and a form the dashboard does not know both mean "answer in the terminal".

<a id="dsgn-ek"></a>

### DSGN-EK — What the card shows and sends

This covers PRD-GJ and PRD-GK. The dashboard turns what the door says into the question, the answers, the command, the flag and the mark that the cards already use (DSGN-DF), and adds the id of the request. So the web page and the terminal dashboard draw it as for the other agents. The mark is made from the id and all of the content.

| Tool of the call | Name of the request | What the card shows as the command |
|---|---|---|
| `write`, `edit` | `edit` | The path of the file and the change |
| `apply_patch` | `edit` | Each entry of `metadata.files`: add, change, delete, or move with the old and the new path, and its change |
| `bash` | `bash` | The whole command, and the folder it runs in when the call names one |
| `bash` | `external_directory` | The same, and the folders outside the project |

The answers are "Allow once" and "Reject".

**The folder of a command.** It stands in the first line, above the command, and so do folders outside the project. The question says how many lines name folders, because a command can hold such a line itself. OpenCode's request does not name the folder, and its window does not show it at that moment. `rm -r *` means something else in another folder. So the plugin keeps the tool of each call, and the arguments of each `bash` call, from `tool.execute.before` until the call ends. The card shows the folder from them.

**Several requests.** The card shows the first one and how many follow. A subagent's request names the subagent.

**A rejection.** OpenCode also rejects the other open requests with the same session id, and ends the turn of that session. The main session and each subagent have ids of their own. So the button says it before it is pressed, for example: "Reject, with 2 more requests of this session; its turn ends". The count is of the requests with that same id.

**In the terminal only.** The card says "answer in the terminal" and why. This holds for:

- every session without a door: outside tmux, in `serve`, `web` or `acp`, with a version of OpenCode that was not tried, in a tmux server that the dashboard does not see (`tmux -L`), or when the door does not answer within one second;
- a question of the agent, whose text the card shows, and a reply that ended with a question;
- every other request: `doom_loop`, which asks whether a call may be repeated once more; the tools of MCP servers; reading, searching, the web, subagents and skills;
- `external_directory` for a tool other than `bash`. When edits are allowed and only the folder is asked for, a `write` goes through with it, and the request names the path and not the content;
- a request with a field that is not known here. Known are `id`, `sessionID`, `permission`, `patterns`, `metadata`, `always` and `tool`. In `metadata` they are, in the order of the table: `filepath`, `diff`; these and `files`; `command`; `command`, `directories`, `patterns`. The arguments known for `bash` are `command`, `description`, `workdir` and `timeout`;
- a request whose call is not known, whatever its name, because the table goes by the tool of the call; and a `bash` request whose command is not that of the call;
- a patch where `files` is missing or has another number of entries than `patterns`, or an entry has an unknown kind;
- a patch that adds a file where one stands, or moves one onto another. OpenCode replaces that file and shows nothing of what is lost;
- a sign that is not shown as it is: the list `UNSEEN` in `answers.py` without the new line and the tab, which are drawn. So a request that holds Windows line ends is answered in the terminal;
- more than 3,000 rows or 200,000 characters. Below that nothing is cut: a long row is wrapped, and from 30 rows on the card says how many there are.

When the record says waiting on a permission and the door has no open request, the card says working: the answer was given a moment ago.

An idle session has no line to type on. Its next prompt is typed in its window.

**Fit with the other agents.** A session with a door has a pane, so `answer` in `live.py` keeps its way: the lock stands under the name of the pane, and the mark is read again before the answer. The pane is found from the recorded process. A browser on another machine gets neither the command nor the mark.

### DSGN-EL — Who can use the door

The checks of DSGN-DI stay in front of it: only a browser on this machine sends an answer. The content of a request is read when the page asks for it and is written to no file and no log.

The rights of the folder keep other accounts out of the door. Every program of the same user can open it.

**The model can answer its own request.** A shell command that OpenCode runs without asking can open the door and allow the request that is open beside it. The review of 2026-12-28 tried it: the request was answered 19 ms after it was asked. In a tmux window the same was possible before, with `tmux send-keys`; the review tried that too. Outside tmux no earlier way is known. This is why the door is open in a tmux window only (ARD-EC). Whoever lets a model run any command without asking has no protection in the other requests, with the door or without it.

**No check of the caller.** The process behind a connection can be read on Linux, and a command OpenCode started was recognized by its parents. It was not when the command was started with `setsid`. Reading it takes a call into the C library from inside OpenCode, where a mistake ends the process. In a tmux window the same command can press the key instead. So the check would cost more than it holds back, and it is left out.

**The dashboard itself** takes an answer from every program on this machine while it has no password, for each of the agents. That is older than this design and not part of it.

**The edit gate and the PR mode** cannot be gone around with an answer: they judge a call before OpenCode asks for the permission, so a refused call never becomes a request. They judge at that moment only. A request that is allowed hours later goes by the verdict of then, and an edit writes the content that was worked out then. Both are the same in the terminal.

## What was tried

All of it on 2026-12-28 with OpenCode 1.19.5 in tmux on Linux, with a home folder of its own and a stand-in for the model service. "Source" is OpenCode's own at the tag `v1.19.5`.

| Case | What happened |
|---|---|
| Reply with the named call: a session that does not exist, a wrong id, the same id twice | `404` each time, and nothing happened. A right one gave `true`. With another session that exists the reply goes through (source; not tried) |
| Answer after the user had answered in the window | `404` |
| Three requests at once, the second answered first | Only the second file was written; the window went on showing the first |
| Reject with two open | Both were rejected, and the turn ended |
| Permission of a subagent | It has the session id of the subagent, and stands in the window of the main session |
| `bash` with a folder inside the project | Neither the request nor the window named the folder; the arguments of the call did |
| `write` to a folder outside, with edits allowed | One request, `external_directory`, with the path and not the content. After "once" the file was written |
| A patch that moves a file, adds one and deletes one | The request names the kinds and the new path in `metadata.files` only. The window shows "Edit a.txt, c.txt, empty.txt". The files that stood at the new path and at the added one were replaced without a word |
| `doom_loop` | No call belongs to it, and `metadata` has the tool and its input (source, `session/processor.ts`) |
| A path OpenCode does not know | Status 200 with the web page |
| An error at load, beside the PR mode `ask` | Loaded in the usual way, the PR mode was gone and `gh pr create` ran. With `import()` and a catch it was refused, also after a syntax error in the new file |
| An error in a timer | `opencode run` ended; a window went on |
| A folder that was there with the rights 755 | It kept them until they were set. The socket had 775 and then 600 |
| `TMUX_PANE` in a tmux pane, and in a second terminal started from there | Set in both. The terminal of the process was that of the pane in the first case only |
| Two sessions of one window | Both waited, and both sent their requests |
| `/exit` and a closed window | The plugin's `dispose` ran |
| `kill -9` | No event; the socket file stayed and refused the connection |
| `opencode run`, `opencode run --pure` | The first rejected every request by itself; the second did not load the plugin |
| A session copied with `POST /session/{id}/fork` | The copy has no parent, so it is a main session |

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether a session of OpenCode is shown | 人决定 | ARD-EA |
| Whether it is answered from the card, and with what | 人决定 | ARD-EB |
| Where the door is open | AI 查完人决定 | ARD-EC, decided by the lead; the owner can widen it |
| Whether a reply reaches exactly one request | AI 查 | DSGN-EJ, tried on 2026-12-28 |
| What the server needs in address and login | AI 查 | Nothing for the client that OpenCode gives the plugin; tried on 2026-12-28 |
| How another version of OpenCode behaves | AI 查 | UNKNOWN for every version but 1.19.5; the card is then shown without an answer |
| How this behaves on macOS | AI 查 | UNKNOWN: it was tried on Linux only |
| Whether a copy of a session made with OpenCode's fork counts as a subagent | AI 查 | No, it has no parent; tried on 2026-12-28 |

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| OpenCode is updated often, and each new version switches the answers off | Wanted: the card says which version was not tried. The trials of DSGN-EJ and DSGN-EK are run again and the version is added to the list |
| The version is read with an inner part of OpenCode's client, `_client`, because no named call gives it. A new version can rename that part | Then the version is not known, and there is no door. The states do not depend on it |
| OpenCode takes away the indentation that all rows of a change share, before it sends the change (source, `tool/edit.ts`) | None. The text of each row and the indentation of the rows to each other stay right, and OpenCode's window shows the same |
| Between the last look and the answer, a file can appear where a patch adds or moves one | None; the time is a few milliseconds, and the terminal does not tell of it either |
| A background subagent, an experiment of OpenCode that is off by default, works on after the main session is idle | None; the card says idle |

## Alternatives Considered

- **Keys pressed in the window, as for Claude Code and Codex.** Rejected: the screen shows a long change only in part and says nothing of a moved file or the folder of a command. In cicidi/walter-worker#275 a prompt read from the screen showed one edit and allowed another.
- **OpenCode's own server on a port** (`--port`). Rejected: the user would have to start every window with it, and without a password every program of the machine, whoever runs it, could answer.
- **The list of requests from OpenCode's server** in place of the events. Rejected: only the inner `_client` can ask for it, and the event already carries the whole request. A request that is no longer open is refused by OpenCode in both cases.
- **`$XDG_RUNTIME_DIR`** as the folder of the socket. Rejected: macOS has none, and a dashboard and an OpenCode that were started in different ways can disagree about it. One path under `~/.ww` holds for both. What it would have given is met in another way: old sockets are removed, and a path that is too long means no door.
- **A file in which the dashboard leaves an answer.** Rejected: the plugin would have to look for it all the time, and the card would not learn whether the answer was taken.
- **Reading the state from `opencode.db`.** Rejected: a request is kept in memory only (source, `permission/index.ts`).
- **`dispose` of the plugin as the end of a session.** Rejected: it does not run after `kill -9`, and the check of the process covers all cases.

## Test plan

The cases are TST-IA to TST-IZ in the [test plan part](../test-plan/web-dashboard-test-plan-live-opencode.md).

## Open Questions

None. QUES-CX, QUES-CY and QUES-CZ in the [entry design](web-dashboard-design.md#open-questions) are answered.

## Reversibility

The state records and the sockets can be deleted; the plugin writes them anew. An answer sent to a session cannot be taken back.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with DSGN-EH to DSGN-EL and QUES-CX to QUES-CZ (cicidi/walter-worker#273) |
| 0.2.0 | 2026-12-28 | After the owner's answer and a review: allow and refuse only, a door in a tmux window only, the kinds of request by name, a file of its own that cannot take the edit gate with it (ARD-EB, ARD-EC) |
| 0.2.1 | 2026-12-28 | After the second review: requests that go away without an event, the plugin's own check of the session, no wait for `live.ts`, the reason in the record, a tmux server that is not seen, no answer without a known call; the test plan |
| 0.3.0 | 2026-12-28 | It is built. The door stands in `door.ts`; it names the subagent; the process is recorded with the first record too; folders stand above the command; rows are counted from 30 on; a killed session has ended at the next look also right after an event |
