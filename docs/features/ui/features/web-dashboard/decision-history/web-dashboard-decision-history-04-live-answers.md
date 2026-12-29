---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Decision History, part 04 (answer a waiting session from the page)

This is a part of the [decision history](web-dashboard-decision-history-02-live-sessions.md). It holds the owner's decisions since 2026-12-16 about answering a waiting session from the Live page. The behavior is in the [design part on answers](../design/web-dashboard-design-live-answers.md). Choices the AI made and the owner has not confirmed are open questions in the [entry design](../design/web-dashboard-design-live-sessions.md#open-questions).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DZ | 2026-12-28 | The window of a Codex session is found by its title, which Codex sets to the session's id. The owner adds the line for it to Codex's settings; nothing writes it without a yes. |
| ARD-DY | 2026-12-28 | A waiting session of Codex is answered from its card like one of Claude Code, with the same checks. A screen that is not surely read takes no answer. |
| ARD-DX | 2026-12-28 | The line to type in on a card of the web page completes a text as the terminal dashboard does. The search line of the page does not. |
| ARD-DM | 2026-12-25 | A permission prompt is read with the command in its box. The mark covers the command, and the card shows it to a browser on this machine only. |
| ARD-DH | 2026-12-16 | Working is marked by a moving figure too: 🧑‍💻, typing. |
| ARD-DF | 2026-12-16 | Idle, waiting and ready are marked by a moving figure: 🧑‍🌾, 🙋, 🙆. |
| ARD-DE | 2026-12-16 | Every session at its empty prompt takes a new prompt from this machine, with the prompt Claude Code suggests; a click fills the box. |
| ARD-DD | 2026-12-16 | An answer is taken only from a browser on the machine the sessions run on, checked on each request of the one port; other machines see the question without a way to send. |
| ARD-DC | 2026-12-16 | The answers of a text question are read from the text of the reply, on this machine, with no model. |
| ARD-DB | 2026-12-16 | A waiting card can be answered from the page: choice dialogs, permission prompts, text questions, and a line of free text. It replaces ARD-CB. |

## Evidence Appendix

### ARD-DZ

Until 0.154.0 each window of Codex was a process of its own, which the start hook wrote down. Since 0.180.0 one background server runs the sessions of all windows, so the process tells no window, and a window can change to another session. An answer has to reach the window of its session and no other.

The owner chose the title of the window on 2026-12-28, in the lead's session, among the ways found in the trials of cicidi/walter-worker#275. With `terminal_title = ["thread-id"]` Codex writes the id there itself, in 0.154.0 and in 0.180.0. The one rule serves both, so finding the window by the process was taken out.

The owner asked for the session's full id in the title. Codex shows 29 of its 36 characters and has no setting for more. The rest is a random end, so the exact 29 characters are taken, and two sessions that share them take no answer.

Chosen by the agent: `ww setup` offers the line, asks for it alone, and leaves a title of the user's own as it is.

Rejected: Codex without its server (`daemon_auto_start` switched off, or `codex --no-daemon`), which takes the Command Center from the owner; the folder of a session or the text on its screen, because two sessions can have the same; no answers for 0.180.0. Evidence: DSGN-EG, measured on 2026-12-28.

**Depends on:** ARD-DY (a waiting session of Codex is answered from its card).

### ARD-DY

The card of a waiting Codex session showed its state and no way to answer. The owner's rule is that every finished feature supports both agents (walter-worker [ARD-U](../../../../walter-worker/decision-history/walter-worker-decision-history.md#ard-u)), so the owner opened an issue for this part (cicidi/walter-worker#275).

The table of decisions in that issue names two more, each as the agent's:

- The safety rules of Claude Code hold without an exception, and any screen that is not surely read is answered in the terminal.
- OpenCode is left to cicidi/walter-worker#273.

Chosen while it was built, by the agent: a text that begins with `!` is refused, because Codex runs it as a shell command without asking (DSGN-EG).

Also chosen by the agent, after a review of 2026-12-28 showed that a card could show one edit and allow another: the text of an edit is read from the file Codex keeps of the session, and only while exactly one call is open there. Rejected: reading it from the screen with stricter rules, because 0.180.0 can scroll the other edit out of sight without a sign; keeping what the hook gets at the request, because the command of an approval is kept in no file of walter-worker; and answering no edit from the card, because the one open call is certain.

Rejected: a guess at a screen that is only partly known, because a wrong key can allow a command. Evidence: the issue, which the owner wrote, read on 2026-12-28; the trials of that day named in DSGN-EG.

**Depends on:** ARD-DB (a waiting card is answered from the page), ARD-DD (only this machine), ARD-DM (the command of a permission prompt), walter-worker/ARD-U (a feature works in both agents).

### ARD-DX

The terminal dashboard completed a typed text, and the web page offered only the one prompt Claude Code suggests. The owner wants the same completion in both (cicidi/walter-worker#271).

The table of decisions in that issue names three more, each as the agent's:

- One algorithm on the server, not a second one in JavaScript.
- Tab takes the rest only when one is shown, so the page stays usable by keyboard.
- The search line of the page is left out.

Rejected: a second algorithm in JavaScript. Evidence: the issue, which the owner wrote, read on 2026-12-28.

**Depends on:** ARD-DD (only this machine), ARD-DE (a session at its empty prompt takes a new prompt), terminal-dashboard/ARD-DS (the rest of a typed text in the terminal).

### ARD-DM

The owner decided this on 2026-12-25 in the feature walter-worker-swarm (its ARD-AC), where the reason and the rejected options are written in full.

Until now the card left the command out, because it can hold a secret (DSGN-DF). So the owner allowed a command without seeing it, and two similar prompts in a row had the same mark.

Answered for the owner: the command goes only to this machine and is kept nowhere; a prompt whose whole command the reader cannot be sure to show is answered in the terminal; a new prompt on the page takes no click for a moment; another machine gets no mark of it.

Rejected: showing the command to every machine that opens the page. Evidence: the owner's answer of 2026-12-25 in session f6a4fba2.

### ARD-DH

The owner saw that working was the one state without a figure and asked for one. A person at a laptop, 🧑‍💻, rocks a little as if typing. This changes ARD-DF's list of states; closed and unknown keep their dot.

Rejected: 👷 and 🏃, which do not say the work is at a keyboard. Evidence: the owner's message of 2026-12-16 in session 6aa508bf.

### ARD-DF

The owner asked for a farmer at work for idle, then picked 🙋 for waiting and 🙆 for ready from the AI's proposals, and asked for figures that move, best as GIFs. Google's animated Noto emoji (881 icons, CC BY 4.0) have no animated 🧑‍🌾, 🙋 or 🙆, so the emoji themselves move by CSS: the farmer hoes, the hand waves, OK bounces. Under reduced motion they stand still.

**后来的修改。** ARD-DH adds working, 🧑‍💻.

Rejected: GIFs of other figures (🌱, 👋, 🙌), which are not the ones chosen; 🤷 or 🛎️ for waiting; 💁 or 🧑‍🍳 for ready. Evidence: the owner's messages and answers of 2026-12-16 in session 6aa508bf; https://googlefonts.github.io/noto-emoji-animation/data/api.json read 2026-12-16.

### ARD-DE

Claude Code shows a suggested prompt, dim, in an empty prompt line, and → takes it. The owner wants it on the card too. It appears mostly on sessions that are idle or ready, so the owner chose that every session at its empty prompt takes a new prompt from the page, with the checks of ARD-DD, and that a click on the suggestion puts it in the box rather than sending it. This widens ARD-DB, which answered only a waiting session.

Rejected: the suggestion on waiting cards only; sending the suggestion with one click. Evidence: the owner's message and answers of 2026-12-16 in session 6aa508bf.

### ARD-DD

The owner first chose "logged in, with the page's header" and then, the same day, said that answering is for this machine only, and asked whether the server can tell that a request comes from this machine or proposed a second port for it. The server can tell, from the address the request came from and the name it was sent to, so one port does it (DSGN-DI). PR #80 of 2026-12-13 used the same checks.

Rejected: any logged-in browser with the page's header; a second dashboard that listens only on this machine, because it is one more service to run and gives the same protection; port 5432, which PostgreSQL already uses here. Evidence: the owner's answers of 2026-12-16 in session 6aa508bf; `ss -ltn` showed `127.0.0.1:5432` in use.

### ARD-DC

For a reply that ends with a question, the answers and the recommended one are taken from the reply's own text: numbered or lettered lines, and words such as "recommend" or "推荐". When none are found the card offers only free text.

Rejected: asking a model to find the answers, which costs money and sends the text off the machine; making every Claude session write a fixed block of answers, which needs every session to follow it. Evidence: the owner's answer of 2026-12-16 in session 6aa508bf.

### ARD-DB

The owner wants a waiting card to say what it waits for, offer the answers and a recommendation, and send the answer the owner clicks back to the session, for all four ways of waiting: choice dialogs, text questions, permission prompts, and a box of free text. On 2026-12-13 the owner had removed the answer buttons of PR #80 (ARD-CB), because seeing the answers was enough and no request of the dashboard should act on a session; this decision reverses that, with the limits of ARD-DD. The keys that answer each kind were measured first (DSGN-DE).

Rejected: keeping the page read-only, as ARD-CB had it. Evidence: the owner's message and answers of 2026-12-16 in session 6aa508bf; tracker ticket cicidi/agent-job-tracker#76; PRs #80 and #81.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with ARD-DB to ARD-DD |
| 0.2 | 2026-12-16 | Added ARD-DE and ARD-DF |
| 0.3 | 2026-12-16 | Added ARD-DG |
| 0.4 | 2026-12-16 | Added ARD-DH |
| 0.5 | 2026-12-25 | Added ARD-DM: the command of a permission prompt is read and shown on this machine |
| 0.6 | 2026-12-26 | Moved from part 05 of the analytics-dashboard decision history (ARD-DO); ARD-DG, the wave of a skill's use, is in usage-graphs |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-28 | ARD-DX (cicidi/walter-worker#271) |
| 0.9.0 | 2026-12-28 | ARD-DY and ARD-DZ (cicidi/walter-worker#275) |
| 0.9.1 | 2026-12-28 | ARD-DY: where the text of an edit comes from, with what was rejected |
