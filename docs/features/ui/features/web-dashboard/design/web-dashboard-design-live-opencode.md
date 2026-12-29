---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Design: sessions of OpenCode on the Live page

A part of the [web dashboard design](web-dashboard-design.md). This is a part of the [live sessions design](web-dashboard-design-live-sessions.md). It meets the [PRD part on OpenCode](../prd/web-dashboard-prd-live-opencode.md). It is a proposal: nothing of it is built, and the code waits for cicidi/walter-worker#275, which changes the same files.

## Problem Statement

A session of OpenCode writes no state record, so the Live page does not know it. Its hooks were kept from writing one, because its messages and tool calls come from its own database ([analytics-listener](../../../../analytics-listener/design/analytics-listener-design.md) QUES-S). That database does not tell whether a session waits for a permission.

## Solution

The plugin of walter-worker runs inside OpenCode and hears of every event there ([walter-worker DSGN-N](../../../../walter-worker/design/walter-worker-design-other-agents.md)). It writes the same state record as the other agents. It also opens a **door**: a Unix socket, which is a file through which programs of one machine talk to each other. Through the door the dashboard asks what a session waits for and sends an answer. The screen is not read and no key is pressed.

## Terms

| Term | Meaning |
|---|---|
| Request | One permission or one question that OpenCode puts before the user. It has an id of its own, `per_…` or `que_…` |
| Main session | The session the user talks to. A subagent is a session with a parent; the main session is the one at the top |
| Door | The socket the plugin listens on for the dashboard |
| Window | One OpenCode started with its screen in a terminal, as opposed to `opencode serve` and `opencode run` |

## Design

### DSGN-EH — The state of a session

This covers PRD-GG and PRD-GL. The plugin hands each event to a small script, which writes the record with `record_state` of `common.sh`, the function the other agents use. So the record has the same fields and the page reads it in the same way.

| Event in OpenCode 1.19.5 | State after it | What else it gives |
|---|---|---|
| `chat.message`, for the main session | working | The prompt |
| `session.status` with `busy` or `retry` | working | Nothing. `retry` comes when the model service does not answer |
| `tool.execute.before`, for the main session or a subagent | working | The tool and what the call is for: the path, the pattern, the address or the description, never the command |
| `permission.asked`, `question.asked` | waiting | The tool that asks |
| `permission.replied`, `question.replied`, `question.rejected` | working when no other request of the session is open, otherwise waiting | Nothing |
| `session.idle`, for the main session | idle, ready, or waiting when the reply ended with a question (DSGN-CC, DSGN-CD) | The end of the reply |
| `session.deleted` | ended | Nothing |

The answer in the terminal and the answer from the card give the same event, so the record is right after both. After Esc, OpenCode sends `permission.replied` with `reject` and then `session.idle`. When it is closed in the middle of a request, only `session.idle` comes, which ends all open requests of that session.

The scripts of one OpenCode run one after another in the order of the events, and OpenCode waits for none of them. One run took about 13 ms on 2026-12-28 (ten runs in 0.13 s on the owner's machine). While support for OpenCode is off, no script is started. When the plugin finds that it was switched off, it writes ended once for each session it had written.

`on-session-start.sh` runs only at the first request to the model, when the session already works. For OpenCode it therefore does not set the state to idle.

The numbers of prompts and tool calls are those of the database plus those since the last turn ended. The database takes in OpenCode's sessions at the next import, so the numbers can be too low until then.

### DSGN-EI — Which sessions have a card, and when it ends

This covers PRD-GH and PRD-GI.

- **A new window** has no card. OpenCode makes the session at the first prompt, and the card comes with it. A session opened again with `opencode -s <id>` sends no event before its next prompt; until then its old card stays.
- **A subagent** has no card. Its tools and its requests count in the card of the main session. When OpenCode does not say which session is the main one, the event is left out.
- **`opencode run`** has no card. It is made for scripts, and OpenCode rejects every permission in it by itself. The plugin knows it from the command line of its process. The background calls of walter-worker use `opencode run --pure`, which loads no plugin at all.
- **Several sessions in one window.** `/new` and the list of sessions leave a session without an event, and it goes on: a session that was left while it waited still waited. So a session that works or waits keeps its card. A session at rest is written as ended when another session of the same window gets a prompt, because no window shows it any more. Its next prompt opens the card again.
- **`opencode serve` and `opencode web`** can have many windows. There no session is ended because another one gets a prompt, and no tmux name is written, because the process is not in the window.

**The end.** The record of the process is written at each prompt, in the form Codex uses: its number and its start time. The page looks whether that process still runs. When it does not, the card says ended. This one rule covers `/exit`, a closed window and `kill -9`. No event is needed for it, and `kill -9` sends none.

The record of the process goes into `~/.ww/analytics/sessions/<id>/process`. That folder gets no `session.yaml`, so the importer passes it over and no session is counted twice.

### DSGN-EJ — The door

This covers the way of an answer for PRD-GJ.

When the plugin is loaded, it opens a socket in `~/.ww/opencode/`. Only the user can enter that folder (mode 0700). The name is the number of the process and a random part, because one `opencode serve` loads the plugin once for each project folder. The state record names the socket. A socket whose process no longer runs is removed when a plugin starts the next time. When the path is too long for a socket (about 100 characters), there is no door.

The dashboard sends one line of JSON and gets one line back.

| Asked | Answered |
|---|---|
| What does this session wait for? | Its open requests as OpenCode lists them, with the arguments of the tool call each belongs to; whether a turn runs; the id, the agent and the model of the last prompt |
| Give this answer to the request with this id | Done, or why not |
| Send this prompt to this session, when its last prompt still is the one with this id | Done, or why not |

The plugin passes an answer on with the client OpenCode gave it. That client calls the server inside the same process. So no port is opened, no address is needed, and no login: it also worked in an `opencode serve` that asks for a password. OpenCode in a window listens on no port at all.

| Answer | Call to OpenCode |
|---|---|
| Permission | `POST /permission/{id}/reply` with `once` or `reject` |
| Question | `POST /question/{id}/reply` with the label of the answer |
| Prompt, or the answer to a reply that ended with a question | `POST /session/{id}/prompt_async` with the text, the agent and the model |

An id is used once. OpenCode takes a request off its list before it goes on, and a second or a late answer gets `404`. What OpenCode writes into a request does not change under its id, so the card and the answer speak of the same command or edit. The arguments of a tool call are different: another plugin could still change them. They are part of the mark, and the dashboard asks the door again right before it sends an answer, as DSGN-DH does with the screen.

### DSGN-EK — What the card shows and sends

This covers PRD-GJ and PRD-GK. The dashboard turns what the door says into the question, the answers and the mark that the cards already use (DSGN-DF), so the web page and the terminal dashboard draw it as for the other agents. The mark is made from the id and all of the content.

| Request | What the card shows as the command | Answers |
|---|---|---|
| `edit` (the tools `write`, `edit` and `apply_patch`) | The files and the whole change | Allow once, Reject |
| `bash` | The whole command, and the folder it runs in when the call names one | Allow once, Reject |
| `external_directory` | The folders, and the command or the file | Allow once, Reject |
| Any other tool, such as one of an MCP server | The name of the tool, the patterns, and all of its arguments | Allow once, Reject |
| A question with one choice | The question and its answers | A click on an answer, or a line of text when OpenCode allows an answer of one's own |

- **Several requests.** The card shows the first of OpenCode's list and how many follow. A rejection also rejects the other open requests of the same session; OpenCode does that, and the card says so beside "Reject".
- **A subagent's request** names the subagent.
- **A question.** OpenCode takes any text as an answer, also one it did not offer. So the plugin compares a clicked answer with the labels of the request first.
- **A new prompt** goes with the agent and the model of the last prompt, and the card names the agent. Without them OpenCode takes its standard agent `build`, which may change files, even when the session was in `plan`. The plugin sends it only when no turn runs and no request is open. A text that begins with `/` is refused, because it would reach the model as plain text and not as a command.
- **Text on the line of the window** is not touched by a prompt from the card.
- **tmux is not needed.** A session outside tmux is answered too.

**In the terminal only.** The card says "answer in the terminal" with the reason when:

- the door does not answer within one second, or OpenCode's answer is not in the form known here;
- a request holds a sign that a terminal or a browser does not show as it is (the list in `answers.py`);
- the arguments of the call are not known, for a tool that says nothing else about itself;
- the request has more than 3,000 rows or 200,000 characters;
- the question has several parts or allows several choices.

When the record says waiting and OpenCode lists no request, the card says working: the answer was given a moment ago.

### DSGN-EL — Who can use the door

The checks of DSGN-DI stay in front of it: only a browser on this machine sends an answer, and another machine sees neither the command nor the arguments. The content of a request is read when the page asks for it and is written to no file and no log.

Every program of the same user can open the door, also one that a model started in a shell. It could allow a request with it. The same program can press keys in the user's tmux today, so the door gives it nothing new. The owner decided not to hold back a model's shell in a similar case (feature-system ARD-W). A sandbox that keeps a program out of the user's files keeps it from the door too.

## What was tried

All of it on 2026-12-28 with OpenCode 1.19.5 in tmux on Linux, with a home folder of its own and a stand-in for the model service. A trial plugin opened the door and wrote down the events.

| Case | What happened |
|---|---|
| Answer `once` through the door | The file was written, and the prompt left the window. The answer took 2 to 6 ms |
| An id that does not exist, the same id twice, an answer after the user had answered in the window | `404`, and nothing happened |
| Three requests at once, the second answered first | Only the second file was written; the window went on showing the first |
| Reject with two open | Both were rejected, and the turn ended |
| Permission of a subagent | It has the session id of the subagent, and stands in the window of the main session |
| `always` for an edit | The next edit did not ask. The rule is kept for the whole process, not for the session (read in the program) |
| A tool of an MCP server | The request says nothing about its arguments. The window does not show them either. The call has them, also when they are changed after our plugin saw them |
| Prompt without an agent, session in `plan` | It ran with `build`. With the agent named it ran with `plan` |
| Prompt while half a line stood in the window | The turn ran, and the half line stayed |
| Two sessions of one window | Both waited, and both were listed |
| `/exit` and a closed window | The plugin's `dispose` ran |
| `kill -9` | No event; the socket file stayed and refused the connection |
| `opencode run`, `opencode run --pure` | The first rejected every request by itself; the second did not load the plugin |
| `opencode serve` with a password and two folders | `401` without the login; the door worked; the plugin was loaded once for each folder |
| A session copied with `POST /session/{id}/fork` | The copy has no parent, so it is a main session |

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether a session of OpenCode is shown | 人决定 | ARD-EA |
| Whether it is answered from the card | AI 查完人决定 | QUES-CX |
| Whether a reply reaches exactly one request | AI 查 | DSGN-EJ, tried on 2026-12-28 |
| What the server needs in address and login | AI 查 | Nothing from inside the process; tried on 2026-12-28 |
| How another version of OpenCode behaves | AI 查 | UNKNOWN for every version but 1.19.5 |
| How this behaves on macOS | AI 查 | UNKNOWN: it was tried on Linux only |
| Whether a copy of a session made with OpenCode's fork counts as a subagent | AI 查 | No, it has no parent; tried on 2026-12-28 |

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The client in the plugin has named calls for a reply to a permission and for a prompt, and none for the list of requests or for a question. Those use its inner part `_client`, which a new version can rename | The door then says that it cannot, and the card says "answer in the terminal". The states do not depend on it |
| The user switched the window to another agent and has sent nothing yet | OpenCode does not tell. The card names the agent the prompt goes to |
| OpenCode takes the indentation that all rows share out of a change before it shows it. This is an inference from its program | The window shows the same change; the card adds nothing to it |
| A background subagent, an experiment of OpenCode that is off by default, works on after the main session is idle | None; the card says idle |

## Alternatives Considered

- **Keys pressed in the window, as for Claude Code and Codex.** Rejected: the screen shows a long change only in part, and a tool of an MCP server without its arguments. In cicidi/walter-worker#275 a prompt read from the screen showed one edit and allowed another.
- **OpenCode's own server on a port** (`--port`). Rejected: the user would have to start every window with it, and without a password every program of the machine, whoever runs it, could answer.
- **A file in which the dashboard leaves an answer.** Rejected: the plugin would have to look for it all the time, and the card would not learn whether the answer was taken.
- **Reading the state from `opencode.db`.** Rejected: a request is kept in memory only (read in the program).
- **`dispose` of the plugin as the end of a session.** Rejected: it does not run after `kill -9`, and the check of the process covers all cases.

## Open Questions

QUES-CX, QUES-CY and QUES-CZ in the [entry design](web-dashboard-design.md#open-questions).

## Reversibility

The state records and the sockets can be deleted; the plugin writes them anew. An answer sent to a session cannot be taken back.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with DSGN-EH to DSGN-EL and QUES-CX to QUES-CZ (cicidi/walter-worker#273) |
