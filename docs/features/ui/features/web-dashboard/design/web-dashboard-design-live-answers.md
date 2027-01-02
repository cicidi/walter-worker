---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Design: answer a waiting session from the page

A part of the [web dashboard design](web-dashboard-design.md). This is a part of the [live sessions design](web-dashboard-design-live-sessions.md). It says how a waiting card shows what the session waits for and how an answer reaches the session. The requirements are in the [PRD part](../prd/web-dashboard-prd-live-answers.md), and the decisions in the [decision history part](../decision-history/web-dashboard-decision-history-04-live-answers.md). Terms such as card, tmux place, and disclosure button are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

## DSGN-DE — What was measured

These facts were measured on 2026-12-15 with Claude Code 2.1.348, in a throwaway session in a tmux pane, by pressing keys with `tmux send-keys` (session 6aa508bf; tracker ticket 76). The design rests on them.

| Case | What Claude Code draws | What answers it |
|---|---|---|
| Choice dialog, one question | The question, then the answers numbered from 1, the last one "Type something else" | The key of an answer's number, alone |
| Choice dialog, two questions | One question at a time, then a page "Submit answers / Cancel" | Each question's number in turn, then 1 |
| "Type something else" | A line to type on | Its number, then the text, then Enter |
| Permission prompt | "Do you want to proceed?", then 1 Yes, 2 Yes and always allow, 3 Yes and switch to auto mode, 4 No | The number; 4 gives "What should Claude do instead?" |
| Text question | The reply, then the prompt line | The text, then Enter |
| Folder trust | Two answers with no numbers | Arrow keys (out of scope) |

Quotes, `$( )`, and other signs in sent text arrived as text and ran nothing. The hooks already record the questions and numbered answers of a choice dialog. The question finder did not take a reply that ended "Reply with A or B" as a question; PRD-DI fixes this.

## DSGN-DF — The screen of the pane is what the session waits on

The list of answers depends on Claude Code's version, and a permission prompt's answers are not in any hook. The server therefore reads the screen of the session's tmux pane (`tmux capture-pane`) each time it gives the live states of a waiting session, and finds the dialog at its foot: the question or the title, and the numbered answers. What the hooks recorded is used only when the pane cannot be read, and then the card offers no answers to click.

Only the dialog is taken from the screen, never the rest of it. From a permission prompt the reader takes the tool's name, the purpose line Claude Code writes under it, and the command in its box (ARD-DM). The command can hold a secret, so it is given only to this machine (DSGN-DI) and is kept nowhere; elsewhere commands stay off the card (DSGN-CB). The reader also reads the pane's lines above the screen and flags a prompt whose whole command it cannot be sure to show (design of walter-worker-swarm, DSGN-N); no answer is taken for a flagged prompt. This was built by IMPL-S of walter-worker-swarm.

A text question's answers come from the text of the reply (ARD-DC). A line that starts with a number or a capital letter and a point, a bracket, or a colon is an answer, as is a table row that starts the same way. The letter or number is what is sent. An answer is the recommended one when it carries "(Recommended)", "推荐", or "建议", or when the reply says "I recommend B" or "建议选 B". When none is found, the card offers only the line of free text.

Each question the card shows carries a mark of what it saw: a short fingerprint (hash) computed from the question and its answers, and for a permission prompt from its command too (ARD-DM); it changes when any of them changes. Another machine gets no mark for a permission prompt. An answer names that mark.

<a id="dsgn-dg"></a>

## DSGN-DG — What the card shows

A waiting card shows, under the two sunken boxes of DSGN-DC, a box that is open even on a folded card:

- what the session waits for: the question, or "permission: Bash — Create empty file" with the command below it (ARD-DM), and for a dialog of several questions each one in turn;
- the answers as buttons in their order, the recommended one in the accent color with a ★, each with the key it sends;
- a line of free text with a Send button. On a choice dialog it gives "Type something else"; on a permission prompt it gives "No" and then the text, which tells the agent what to do instead. The empty line names the agent, Claude or Codex.

While the owner types in that line, whatever kind of question it belongs to, the likely rest of the text stands dim behind the cursor (ARD-DX). Where it comes from is written in the terminal dashboard's design, under [The rest of a typed text](../../terminal-dashboard/design/terminal-dashboard-design.md#the-rest-of-a-typed-text); `src/ww/dashboard/completion.py` holds these rules once, for both dashboards. `→` at the end of the text or Tab takes the rest, and Escape hides it. With no rest shown, these keys do what they always do, so Tab leads to the next control. Enter and Send send what stands in the line, never the dim rest. While an input method is composing a sign, for example a Chinese one, no rest is shown and no key is taken from it.

The typed text has the color `ink`, 14.8 to 1 on the ground of the line, and the rest `ink-3`, 5.4 to 1. Between the two it is 2.7 to 1, so the rest can be read and is not taken for typed text. When a text fills the line, it moves to the left, so that the rest or its beginning is seen.

On another machine the box shows the same question and answers as text, without the buttons, the line of free text, or the command of a permission prompt, and says "answer on this machine". A flagged prompt says "answer in the terminal". A new permission prompt under an open box takes no click for a moment and says that it is new (ARD-DM). A question that takes several answers at once, a dialog without numbers, and a session outside tmux show the question and "answer in the terminal".

After a click the buttons are disabled and the box says "sent". When the session moves on, the box disappears with the next draw. When the answer is refused, the box says why: the session has moved on, it is no longer in its pane, or the request did not come from this machine.

This clause covers PRD-EW and PRD-GE.

The terminal dashboard does the same (walter-worker-swarm DSGN-N).

## DSGN-DH — How an answer is sent

The page posts to `/api/v2/sessions/{id}/answer` the mark of what it saw, and either the numbers of the answers or a line of text. The server then:

1. refuses the request unless it comes from this machine (DSGN-DI) and carries the header the page sends with every change (`X-Coworker-Dashboard`, which another site's page cannot set);
2. asks Claude Code again which sessions run, and reads the session's pane again;
3. refuses with 409 when the session no longer waits, or the dialog on its screen has another mark;
4. reads the pane once more and compares the mark, as the last thing before the key, because the other sessions were looked at in between; this makes the gap smaller but cannot close it;
5. presses the keys in the pane named by its tmux id (`%7`), so that no other pane gets them. For a click, that is the number of the answer clicked. A dialog of several questions shows one question at a time and then the page "Submit answers / Cancel"; the card shows each of them in turn, and each is answered by one click. For text, first the number of "Type something else" or of "No" when the dialog has one, then the text as one paste, then Enter. The text is pasted only when the pane surely shows the line it goes to. After "Type something else" that is the dialog with that line open, whose footer says "enter to submit". After "No" it is the session's empty prompt line, with no dialog, seen twice in a row. The pane is read once more before Enter. In every other case nothing more is pressed and the page says so, because Enter would take the highlighted answer of a dialog that came up.

A dialog of several questions is answered by clicks only; its line of free text is not offered, because a text would have to be placed among the other answers.

Four things stop an answer before a key is pressed, for Claude Code and for Codex:

- **The pane is in copy mode**, where a key scrolls and does not reach the session, or tmux sends its keys to every pane of the window (`synchronize-panes`). tmux says so in the same call that reads the screen. The card keeps its question, and the answer is refused with the reason. The advice is to leave the mode with `q`, which ends it with the keys of vi and of emacs alike (tried in tmux 3.4 on 2026-12-28) and which a prompt of Codex ignores. Enter must not be named: with the keys of vi it ends the mode, and a second one takes the marked answer.
- **Another answer is on its way to this pane.** One answer at a time holds a lock on a file per pane, in `~/.ww/analytics/answers/`, from the last reading of the screen until the question it answered is gone from it, or for two seconds at most. For OpenCode it is held longer: while the door is told the answer, up to 10 seconds (`REPLY_S` in `opencode_asks.py`, the desk's time in [DSGN-EJ](web-dashboard-design-live-opencode.md#dsgn-ej)), and then for up to 40 more looks at the open requests, each of which can wait one second for the door (`answer` in `live.py`). A second answer to that pane is refused with 409 all that time. The page and `ww dashboard` use the same lock.
- **Another answer was given after this one was asked for.** The file holds the time of the last one. A time that lies in the future or cannot be read stops nothing. So a double click cannot allow the prompt that comes next.
- **The text holds a control character** other than a tab or a new line. It could end the paste, and the rest would then press keys.

For a session of Codex see DSGN-EG.

Text is at most 2,000 characters. It goes to tmux through its paste buffer, never through a shell, and is pasted as one block (bracketed paste), so its new lines stay part of the answer, as measured on 2026-12-16. Neither the server nor its log keeps it; the log says only what kind of answer was sent to which session (PRD-DJ).

## DSGN-DI — Only from this machine

The server listens beyond this machine only when a password is set, and then every request needs that password ([DSGN-A](web-dashboard-design.md)). A server without a password answers only this machine. A request may send an answer only when all of these hold (ARD-DD):

- the address it came from is a loopback one, `127.0.0.1` or `::1`: the address a machine uses to reach itself, which no other machine can send from;
- the name it was sent to, in its `Host` header, is `localhost`, `127.0.0.1`, or `[::1]`, so that a foreign name pointed at this machine is refused;
- it carries no header a proxy adds, such as `X-Forwarded-For` or `Forwarded`, because a proxy on this machine would make any request look local.

The live states tell the page whether this request could send, so that the buttons are drawn only where they work. The same checks decide whether the command of a permission prompt is given (ARD-DM) and whether a typed text is completed (DSGN-DK). Someone who logs in to this machine over SSH and sends a request from there passes these checks; that person can already attach to the tmux session and type, so nothing new is opened for the owner's own account. Another account on this machine is a different case: when the dashboard has no password, it can read the command here although it could not attach to the owner's tmux. A proxy on this machine that adds no forwarding header, and the far end of an SSH tunnel, look like this machine too.

## DSGN-DJ — The question finder

A reply counts as a question when its last paragraph ends with a question mark, as before, or when it asks the owner to pick among answers it lists: "Reply with A or B", "Pick one", "回复 A 或 B", "选 A 还是 B", and the same with numbers (PRD-DI).

## DSGN-DK — The suggested prompt and a new prompt

A session in tmux that is waiting, idle, or ready, whose screen ends with an empty prompt line, takes a new prompt from the page. The box then has no question and shows the placeholder "Send a prompt" (ARD-DE). Claude Code may show a suggested prompt in that line, drawn dim (the terminal's faint style). The server reads the screen with its colors (`tmux capture-pane -e`), takes the dim text after the prompt sign as the suggestion, and leaves it out when it decides whether the line is empty. The card shows it above the box with 💡. A click on it, or → in the empty box, puts it in the box, as → does in the terminal; Send sends it as typed text. On another machine the suggestion shows as text, and a card with neither a question nor a suggestion shows no box.

### How the page gets the rest of a typed text

After a short pause in typing the page posts the text to `/api/v2/sessions/{id}/completion` and gets the whole completed text, or nothing. The text goes in the body of the request, so it stands in no address. Neither the server nor its log keeps it (PRD-DJ).

Earlier prompts can hold private text. The request is therefore refused by the same checks as an answer: the header of DSGN-DH, step 1, and the machine it comes from (DSGN-DI).

The server itself finds the session's project and the prompt Claude Code suggests. It takes both from the last live states it gave, because these are what the card shows.

The terminal dashboard reads the earlier prompts once, when it starts. The server runs for weeks, so it reads them from the database at each request, and the commands from the disk. A prompt is in the database when the turn it began has ended; from then on it is offered. A request took about 60 ms on 2026-12-28, with 3,000 prompts among 300,000 made-up messages (issue #271). It runs beside the server's event loop, so other requests do not wait for it.

The page drops an answer that belongs to an older text. When only Claude Code's suggestion changes, the page changes the words of 💡 alone, so that the line keeps its cursor and its rest.

## DSGN-DL — The figure of a state

In place of the dot before the state's name, working shows 🧑‍💻, idle 🧑‍🌾, waiting 🙋, and ready 🙆 (ARD-DF, ARD-DH). Each moves by a CSS animation: the typist rocks, the farmer tilts forward and back as if hoeing, the raised hand waves and rests, OK bounces. Closed and unknown keep their dot. Under `prefers-reduced-motion` the figures stand still.

<a id="dsgn-eg"></a>

## DSGN-EG — A session of Codex

Codex draws its prompts in another way than Claude Code, so the reader has a part of its own for it (`read_codex` in `answers.py`). It gives the same result: a question, its answers, the line of free text, the mark and the flag. The page and the terminal dashboard draw and send that result as they do for Claude Code. This covers PRD-GF.

### The window

Codex has no list that tells which window shows a session. The window is found by its title (ARD-DZ). With `terminal_title = ["thread-id"]` under `[tui]` in its `config.toml`, Codex writes the session's id into the title of its window. tmux keeps that title for each pane. In 0.154.0 a sign that turns (`⠋`, `⠙` and so on) stands behind it for about 40 ms when a turn begins. A pane counts for a session only when all of this holds:

- Its title is the id and nothing else. Codex writes the first 29 of the 36 characters and three points; both forms are taken, also with that one sign behind them. An id that stands inside a longer title does not count.
- It is the only pane of the tmux server with that title, and no second session shown on the page has the same 29 characters.
- Codex runs in the foreground of that pane, as `ps` tells it. The background server and `codex exec` do not count.

The title is read in the same call to tmux as the screen, each time the screen is read: before the key, before a text, before Enter and after it. A pane whose title has changed cannot be read, so nothing more is sent.

| What the card finds | What it says after "answer in the terminal" |
|---|---|
| The setting is not in `config.toml` | Its window is not known, the line to add, the file and the table to add it in, and that `ww setup` can do it. An idle card says this too |
| The setting is there and no pane has the title | No tmux window shows it now; one that was open before the title was set has to be opened again |
| Two panes have the title | More than one tmux window shows it |

The name of the tmux window on the card comes from the pane that was found. The name the hooks write down is not shown, because it can be that of another window.

`ww setup` offers to write the line, and asks for it alone ([install-and-uninstall DSGN-V](../../../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-v)).

#### What a wrong title could do

A title is text, and every program in a pane can set it. If a pane had the title of a session it does not show, an answer meant for that session could go to it.

| How a title can be wrong | What stops it |
|---|---|
| A program or a file's text sets the id of a session as the title of its own pane | The session's real window has the title too, so there are two, and none is taken. Without a real window, a program with the name `codex` must run in the foreground of that pane |
| Codex was killed or stopped, and its title stayed | Codex no longer runs in the foreground there |
| Codex in that pane runs a command that sets the title | Codex runs its commands without the pane's terminal. An allowed command that wrote a title to its output and to `/dev/tty` did not change that of the pane (tried with 0.180.0 on 2026-12-28) |
| `/new`, the Command Center or `codex resume` changes the session in a window | Codex changes the title first and draws the new session about 4 ms later, as measured on 2026-12-28. The old id is then gone already |

For the pane that is taken, the mark still has to fit. A key goes to an approval only when the same command stands there as on the card. Two risks are left. Between the last reading and the key the screen can change, as for Claude Code (DSGN-DH). And a program that runs as the same user can take the name `codex` and set a title; it could press keys through tmux itself as well.

### What was measured

These facts were measured on 2026-12-28 with Codex 0.180.0 and 0.154.0 in tmux 3.4, with a stand-in for the model service. The prompts that were tried look the same in both versions.

| Case | What Codex draws | What answers it |
|---|---|---|
| Approval of a command | "Would you like to run the following command?" in bold, the environment, the reason, `$` and the command, the numbered answers, "Press enter to confirm or esc to cancel" | The number, alone |
| Approval of an edit | "Would you like to make the following edits?" with the names of the files. The edit itself stands above, as a part of the conversation | The number, alone |
| "No, and tell Codex what to do differently" | The turn ends, and the line to type on is empty | Its number, then the text, then Enter |
| Text question, or an empty line | The line `›` with "Ask Codex to do anything" in dim letters; in 0.180.0 it stands between two rules | The text as one paste, then Enter |
| An approval that is too tall for the pane | The title, and "[… 66 lines] ctrl + a view all" in place of the rest; in a very low pane not even the title or the last answers | The terminal only |

### When a prompt is certain

Codex draws no border. It puts two spaces before every row of a command, a reason and a file's text, so nothing in them can stand at the left edge. The reader goes up from the footer to the first row that begins at the left edge; what lies between is the prompt. It is read only when all of this holds, and flagged otherwise:

- It has exactly one title that is known here, in bold. A command that holds a title of its own gives two.
- There is a row at the left edge above it, so its beginning is not lost, and no row says that lines were left out. Only the last 3,000 rows of the pane are looked at.
- One answer is marked with `›` at the left edge. The answers are numbered from 1 without a gap, and the last one is "No, and tell Codex what to do differently", so none is cut off.
- The rows above the command have the names known here: the environment, the reason, a permission rule.
- It holds no sign that a terminal does not show as it is.

Every row between the title and the answers is shown, as the question or as the command. So a text that is made to look like a part of the prompt can shift the border between the two, but its rows are still on the card. Codex draws no tab, no sign that steers a terminal and none that is not seen: `touch`, a tab and `a.txt` stand there as `toucha.txt`. Its prompt does not name the folder and the shell that a call can ask for either. So the command is looked up among the calls without a result in the session's own file (see "When an edit is certain"):

- When one of them fits what is drawn, the card shows it as the model wrote it. A tab stays a tab, and a sign that is not seen is named, such as `<U+200D>`. The folder and the shell stand before the reason when the call names them.
- When two that differ are drawn alike, the prompt is flagged.
- When none fits, the card shows what is drawn. A tab or such a sign is then not seen, and a folder or a shell is not named. This holds for a command that a program of the model runs (a tool such as `exec`).

When one reply asks for two commands, Codex shows the prompts one after the other. The command stands inside its prompt, so the one on the card is the one that is allowed (tried with both versions, three replies each).

### When an edit is certain

The prompt of an edit names only its files. The screen cannot say which edit is meant, or whether all of it is there. Seen on 2026-12-28:

- When one reply asks for two edits of the same file, Codex draws both and then the prompt for one of them. This can be the upper one.
- Codex 0.180.0 shows only the first three rows of each file, and "+ Show details" below. A line of the file can look like that row.
- In 0.180.0 the mouse wheel scrolls the conversation behind the open prompt, and no sign says that something is out of sight.

So the text of an edit comes from the file Codex itself keeps of the session, `sessions/<year>/<month>/<day>/rollout-*-<id>.jsonl` in its folder. Each call of the model is written there, and its result when it has one. An approval can only be about a call without a result. The edit is taken only when all of this holds:

- There is one such file for the session, and each of its lines that tells of a call can be read to its end.
- In the turn that runs, exactly one call has no result.
- That call is an edit: the tool `apply_patch`, or a shell command that holds a patch.
- The patch names as many files as the prompt, and they fit each other.
- It holds no sign that steers a terminal or turns the reading direction. Any other sign that is not seen is named on the card, such as the `<U+200D>` that joins two emoji.

The card then shows the call as the model wrote it, whole, however long it is. The text is part of the mark, and the file is read again right before the key. walter-worker keeps the text nowhere (DSGN-DF).

In every other case the card says "it is not certain what it asks for", and the edit is answered in the terminal. So the first of two edits that one reply asks for is always answered there. The second one can be answered from the card once the first has its result. When the first prompt was for the later call, its result is written only after the other call has one too, and both are answered in the terminal.

### The state

Codex tells when it asks for an approval, but nothing when the owner has answered in the terminal. While the approved command runs, the record still says waiting. When the screen then shows "esc to interrupt" above the line, the card says working and takes no answer. A question of Codex's own tool `request_user_input` has no event either. The card says waiting when that was the last tool and the screen shows neither the line nor a running turn. The second approval that one reply needs has no event of its own either: the last one is the end of the first call, which says that the turn runs. So the screen of a working session is read too, and an approval on it makes the card say waiting.

### Sending, and what is not sent

It is as in DSGN-DH, with three differences:

- An answer to a text question is pasted. An Enter that follows typed letters at once counts as a new line in Codex.
- A text that begins with `!` is refused, because Codex runs it as a shell command without asking, also when it is pasted. A text that begins with `/` is sent, and Codex obeys it: `/quit` ends the session.
- After Enter the line is looked at once more. When the text still stands in it, for example because a list of files opened for a word with `@`, the card says that it was not sent. From the next look on it says "a text stands on its line already", as it does for every line that is not empty. While a list is open below the line, as 0.154.0 leaves it after a word with `@`, the line cannot be read and an idle card says nothing.

The rest of a typed text is offered as for Claude Code, except for a text that begins with `/` or `!`. Codex runs those as commands of its own or of the shell, and what walter-worker knows after `/` are the commands and skills of Claude Code.

### What takes no answer here

The card says "answer in the terminal" and why. This holds for a session whose window is not found, an edit that is not certain, a prompt that is flagged in another way, a dialog that is not known here (the grant of permissions, a question of `request_user_input`, a menu, the Command Center beside the session), and a line someone has begun to type on.

### Codex 0.180.0

This version was installed on the owner's machine on 2026-12-28. Four things are different from 0.154.0:

- Sessions run in a background server (`codex app-server`), which one window starts and all windows share. The hooks run there, so the process and the tmux name they write down tell no window. This is why the title is used, for both versions.
- The line to type on stands between two rules, and the row that says a turn runs stands above them. In shell mode a `!` stands in place of `›`, and the line takes no text from here.
- The Command Center shows the running sessions beside the current one and can switch to them. While it is open, no line is read.
- An edit is folded after three rows of a file, and the conversation can be scrolled behind a prompt (see "When an edit is certain").

A session goes on in the server when its window is closed. When it waited, it still waits: the Command Center lists it as "Needs input", and its card says waiting, with no window to answer in. `codex resume <id>` opens it again. An idle session stays on the Live page as well until the server stops.

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| Which ways of waiting are answered | 人决定 | ARD-DB |
| Where a text question's answers come from | 人决定 | ARD-DC |
| Who may send an answer | 人决定 | ARD-DD |
| Which keys answer each dialog | AI 查 | DSGN-DE, measured on Claude Code 2.1.348 |
| Reading the pane's screen rather than the hooks | AI 查完人决定 | DSGN-DF; accepted by the owner on 2026-12-26 (QUES-CM) |
| Whether a new line inside pasted text reaches Claude as part of the answer | AI 查 | Yes with bracketed paste, measured 2026-12-16 on Claude Code 2.1.348 (session 6aa508bf); TST-FE checks it again |
| What a later Claude Code version draws | AI 查 | UNKNOWN; the card then offers no buttons, and TST-FE is run again after an update |
| Which keys answer each prompt of Codex | AI 查 | DSGN-EG, measured on Codex 0.180.0 and 0.154.0 |
| What another version of Codex draws | AI 查 | UNKNOWN for every version but 0.154.0 and 0.180.0. A prompt that is not known is flagged, and TST-HR is run again after an update |
| Where the text of an edit comes from | AI 查 | The session's own file of Codex (ARD-DY). Tried with both versions on 2026-12-28 for a patch in a shell command |
| With which tool the real model edits in Codex 0.180.0 | AI 查 | UNKNOWN: no real model was called. The stand-in was not offered `apply_patch`, so that form is covered by a made-up case only. An edit from inside a program (a tool such as `exec`) is answered in the terminal |
| How this behaves on macOS | AI 查 | UNKNOWN: it was tried on Linux only |
| How the window of a session is found | 人决定 | ARD-DZ |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with DSGN-DE to DSGN-DJ, from tracker ticket 76 |
| 0.2 | 2026-12-16 | DSGN-DK, the suggested prompt, and DSGN-DL, the figures |
| 0.3 | 2026-12-16 | DSGN-DL adds working (ARD-DH) |
| 0.4 | 2026-12-25 | DSGN-DF and DSGN-DG: a permission prompt's command is read, is part of the mark, and is shown on this machine (ARD-DM). Not built yet: IMPL-S of the feature walter-worker-swarm builds it |
| 0.5 | 2026-12-26 | Moved from a part of the analytics-dashboard design (ARD-DO) |
| 0.6 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7 | 2026-12-26 | IMPL-S of walter-worker-swarm is built (7f66fcb5, 578b8a43). Another machine gets the answer "Yes, and don't ask again" without its end, which names the command. DSGN-DI says for whom the check can be wrong |
| 0.8 | 2026-12-26 | DSGN-DH: the pane is read once more right before the key (8147ba4f, found by IMPL-P of walter-worker-swarm) |
| 0.9 | 2026-12-26 | The clauses name the new requirements PRD-EW |
| 0.10 | 2026-12-26 | QUES-CM answered |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.2 | 2026-12-27 | DSGN-DI: when the server listens beyond this machine and when it asks for a password (DSGN-A) |
| 0.11.0 | 2026-12-28 | DSGN-DG, DSGN-DI, DSGN-DK: a typed text is completed as in the terminal dashboard (cicidi/walter-worker#271) |
| 0.11.1 | 2026-12-28 | DSGN-DG: the colors of the typed text and the rest, and a text that fills the line; PRD-GE and ARD-DX are named |
| 0.12.0 | 2026-12-28 | DSGN-EG: a session of Codex, found by the title of its window; DSGN-DG and DSGN-DH point to it (cicidi/walter-worker#275) |
| 0.12.1 | 2026-12-28 | DSGN-EG: the text of an edit comes from the session's own file of Codex and has to be certain; the second approval of a reply is shown; claims made exact. DSGN-DH: one answer at a time, copy mode, control characters (cicidi/walter-worker#275) |
| 0.12.2 | 2026-12-28 | DSGN-EG: a command is shown as the model wrote it, with its folder and shell; signs that are not seen are named; the turning sign in a title. DSGN-DH: how to leave copy mode, a damaged lock file (cicidi/walter-worker#275) |
