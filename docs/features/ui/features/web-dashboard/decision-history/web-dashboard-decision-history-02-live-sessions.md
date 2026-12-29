---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Decision History, part 02 (live sessions)

This document holds the owner's decisions since 2026-12-12 about the board of running sessions. Decisions about a card are in [part 03](web-dashboard-decision-history-03-live-cards.md), and those about answering a session in [part 04](web-dashboard-decision-history-04-live-answers.md). Choices the AI made and the owner has not confirmed are not here; they are open questions in the [design](../design/web-dashboard-design-live-sessions.md#open-questions).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-EC | 2026-12-28 | A session of OpenCode is answered from its card only when it runs in a tmux window. The lead; the owner can widen it. |
| ARD-EB | 2026-12-28 | A waiting session of OpenCode is answered from its card with allow or refuse, and with nothing else. The owner. |
| ARD-EA | 2026-12-28 | A session of OpenCode has a card on the Live page and in `ww dashboard`, like one of Claude Code or Codex. |
| ARD-CQ | 2026-12-14 | Of the rule files only the `CLAUDE.local.md` of the checkout is counted and shown. |
| ARD-CN | 2026-12-14 | The dashboard shows the figures of the status line in real time. Where its cost and the database's differ, the status line's is shown. |
| ARD-CK | 2026-12-14 | The tiles on a session's row open the local Markdown files, the rule files included, and not the HTML pages. |
| ARD-CJ | 2026-12-14 | A session's row shows its files as tiles with a color and a sign for each kind: the rule files first, then the spec documents with their lines, and the progress of tasks and tests last. The tmux place is said as "screen 1", "screen 2". |
| ARD-CE | 2026-12-13 | Each session shows its feature, with a link to the feature's spec pages, and the progress of that feature's spec, read from the documents as they are now. The SDD skills keep the marks that make progress countable. |
| ARD-CD | 2026-12-13 | Each session shows how full its context is and how long its `CLAUDE.md` and `CLAUDE.local.md` are. |
| ARD-CC | 2026-12-13 | A session is idle (grey), working (blue), waiting (yellow), or ready (green). The board can be read by project or in four columns by state. |
| ~~ARD-CB~~ | ~~2026-12-13~~ | ~~The page shows a question and its answers and offers no way to answer.~~ Superseded by ARD-DB in part 04. |
| ARD-CA | 2026-12-12 | A session open in a tmux window is on the board; one that has exited leaves it; one without activity for 48 hours counts as exited. |
| ARD-J | 2026-12-12 | Each session shows a live state: working, waiting, or idle. |
| ARD-G | 2026-12-12 | The Sessions page shows every field the Claude Code status line shows for a session. |

## Evidence Appendix

### ARD-EC

A review on 2026-12-28 tried what a model can do with the way of the answer. A command that OpenCode ran without asking opened the socket and allowed the request that was open beside it. In a tmux window the model could do that before, by sending the key to its own pane; outside tmux it could not. The lead therefore keeps the answers to sessions in a tmux window, so that nothing new is opened.

Rejected: answers outside tmux; a check of the calling process as protection, because a detached program is not recognized ([DSGN-EL](../design/web-dashboard-design-live-opencode.md)). Evidence: the review, points 1 and 20; the trials named in the design part.

**Depends on:** ARD-EB (allow or refuse from the card).

### ARD-EB

The issue left the answers out, "as for Codex", when Codex was not answered either. A trial showed that a reply can go to exactly one request (QUES-CX). The owner was asked whether a waiting session of OpenCode may be answered from its card with allow or refuse, and said yes on 2026-12-28, in the lead's session.

The lead reads the yes as it was asked: no new prompt, no typed reply, no "Allow always". This also takes out two traps the trials found: a prompt with one more field switches the asking off for the session, and a prompt without its agent runs with `build` in a session that was in `plan`.

Rejected: the cards of Claude Code and Codex as the measure, which take text too. Evidence: the owner's answer, as the lead passed it on; the review of 2026-12-28, points 3 and 13.

**Depends on:** ARD-EA (the card), ARD-DD (only this machine), ARD-DM (the command of a permission prompt).

<a id="ard-ea"></a>

### ARD-EA

The owner decided in cicidi/walter-worker#273 that OpenCode gets what Codex got, the Live page among it. Requirement R4 of cicidi/walter-worker#273 asks for the card: the states working, waiting, idle and ended, one card for a session with its subagents, and none for a background call of walter-worker.

The issue leaves out answering such a session from the card. Its table names that rule, "show instead of answer", as the agent's. The answers were decided after it (ARD-EB).

Chosen by the agent: the plugin inside OpenCode writes the state record, because OpenCode's database does not tell that a session waits. How it does so is in the [design part on OpenCode](../design/web-dashboard-design-live-opencode.md). Rejected: reading the database or the screen. Evidence: the issue, read on 2026-12-28; the trials named in the design part.

**Depends on:** ARD-J (each session shows a live state), ARD-CC (the states), walter-worker/ARD-T (OpenCode).

### ARD-CQ

The owner looks after the `CLAUDE.local.md` of a worktree and does not care how long `CLAUDE.md` is.

Rejected: counting `CLAUDE.md` too, and the files of the folders above. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CI.

### ARD-CN

The figures were shown only in each terminal. The database is updated after each reply, so its figure is the older one.

Rejected: showing them in the history instead of on the Live page; showing the database's cost. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CX.

### ARD-CK

Most changes are made in Markdown, and the HTML is built later or not at all, so a link to the HTML shows an old text or nothing. This changes ARD-CE only for the files; the feature's name still links to the spec pages.

Rejected: a `file://` link, which a browser does not open from a page that came over `http://`. Evidence: the owner's instruction of 2026-12-14 in session `7e0f5b0a`; DSGN-CR.

### ARD-CJ

The files were listed as lines of text in one color, and the owner could not tell them apart. The owner asked for something like a game, where every item and skill looks different, and gave the order of the parts.

Rejected: tmux's own `0.0` and `0.1`, and "pane 0" and "pane 1", which the owner found hard to understand. Evidence: the owner's two instructions of 2026-12-14 in session `7e0f5b0a`; DSGN-CE, DSGN-CQ.

### ARD-CE

The owner wants to see on the monitor what stage each session's feature has reached, while the spec is still being written. Published pages are always older than that work, so progress cannot be read from them.

Rejected: showing only a link to the published pages. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CH to DSGN-CL.

### ARD-CD

A long rule file and a full context both make a session slower and less exact, and neither can be seen without opening the session.

**后来的修改。** ARD-CQ leaves `CLAUDE.md` out; only `CLAUDE.local.md` is counted.

Rejected: nothing was weighed against it. Evidence: the owner's two instructions of 2026-12-13 in session `7e0f5b0a`; DSGN-CG and DSGN-CI.

### ARD-CC

The owner first asked for one column per state, then for labels on the sessions of each project, because columns alone pull the sessions of one project apart, and settled on having both views. "In review" got no state of its own: while an agent reviews, the session works, and when the owner has to review, the session is ready.

Rejected: a state for errors, which the owner has never met; the colors of the day before, with working green and idle blue. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CC to DSGN-CE.

### ARD-CB

A version with buttons was merged on 2026-12-13 in PR #80. A click pressed the key of the answer in the session's tmux pane, and only a browser on the same machine could do it. The owner then decided that showing the question and its answers is enough. Without the buttons no request of the dashboard can act on a session, which matters because the dashboard can be reached from other machines with a password over plain HTTP.

Rejected: the buttons of PR #80, removed in PR #81; fixed Yes and No buttons for questions asked in plain text. Evidence: the owner's instruction of 2026-12-13 in session `7e0f5b0a`; DSGN-CF.

### ARD-CA

A session can be forgotten in an open window. The owner set the limit after which it no longer counts.

Rejected: leaving a session on the board for as long as its process lives. Evidence: the owner's instruction of 2026-12-12 in session `7e0f5b0a`; DSGN-CB.

### ARD-J

The owner runs many sessions in tmux and wants to see on one page which are working, which wait for input, and which are idle.

Rejected: reading the state from `closed_at`, which is written at the end of every turn. Evidence: the owner's instruction in session `b433a4a3`; DSGN-J.

**后来的修改。** ARD-CC added a fourth state, ready.

### ARD-G

The owner watches these fields in the terminal and wants the same ones on the page, so that a session reads the same in both places.

Rejected: showing only what the database records, which lacks the tmux session name, effort level, and context use, among others. Evidence: the owner's instruction in session `b433a4a3`; DSGN-F.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with ARD-CA to ARD-CG |
| 0.2 | 2026-12-13 | Added ARD-CH and ARD-CI |
| 0.3 | 2026-12-14 | Added ARD-CJ |
| 0.4 | 2026-12-14 | Added ARD-CK |
| 0.5 | 2026-12-14 | Added ARD-CL |
| 0.6 | 2026-12-14 | Added ARD-CM, decided 2026-07-27 |
| 0.7 | 2026-12-14 | Added ARD-CN, ARD-CP, ARD-CQ, ARD-CR, and ARD-CS |
| 0.8 | 2026-12-16 | ARD-CB is superseded by ARD-DB |
| 0.9 | 2026-12-26 | Moved from part 03 of the analytics-dashboard decision history (ARD-DO). ARD-G and ARD-J came from its entry; the decisions about the site, the summary and the usage pages went to their own documents |
| 0.10 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.2 | 2026-12-27 | The part numbers of live cards (03), live answers (04) and ARD-DB (04) match their files |
| 0.11.0 | 2026-12-28 | ARD-EA: a session of OpenCode has a card (cicidi/walter-worker#273) |
| 0.12.0 | 2026-12-28 | ARD-EB and ARD-EC: allow or refuse from the card, in a tmux window (cicidi/walter-worker#273) |
