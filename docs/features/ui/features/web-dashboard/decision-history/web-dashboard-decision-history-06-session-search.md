---
feature: web-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Decision History, part 06 (search the text of recorded sessions)

This is a part of the [decision history](web-dashboard-decision-history-05-session-history.md). It holds the owner's decisions of 2026-12-25 about searching the text of recorded sessions. The behavior is in the [design part on the search](../design/web-dashboard-design-session-search.md). The choices the AI made were the open questions QUES-CO to QUES-CR in the [entry design](../design/web-dashboard-design-session-history.md#open-questions); the owner answered them in ARD-DN. QUES-CN, the name of the command, was answered by ARD-DK.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DP | 2026-12-25 | The Session history gets a search bar that uses the search of `ww search`. This replaces ARD-DJ. |
| ARD-DN | 2026-12-25 | The note a session gets at its start names `ww search`, after CLAUDE.local.md and the tracker. The search stays as built: no index, all terms of a query in one message, and redaction by the fixed patterns. |
| ARD-DK | 2026-12-25 | The search command is `ww search`. `ww` is added as a second name of the `coworker` program, and both names work. Giving up the name `coworker` everywhere is left for a later change of its own. |
| ARD-DJ | 2026-12-25 | Replaced by ARD-DP the same day. The search is a command of the terminal. No page of the dashboard gets a search box. |
| ARD-DI | 2026-12-25 | The text of recorded sessions can be searched, and each session found is given with the command that resumes it. The specification is written before the code. |

## Evidence Appendix

### ARD-DP

Later on 2026-12-25 the owner asked for a search bar on the Session history, with walter-worker's own search behind it, and named the columns (tracker ticket cicidi/agent-job-tracker#98). That is the new decision ARD-DJ said a page would need.

Two points were open in the ticket. On 2026-12-26 the AI proposed an answer to both and the owner said "go" (session `fc763524`). The columns stand in the last order the owner gave. A session is described by its outcome summary, and by the text that was found when it has none.

Rejected: a model that writes a description for each session found. It would send text to a provider and make the owner wait. Rejected: a full-text search of its own for the page, because two searches would find different things for the same words.

### ARD-DN

The owner read the four open questions on 2026-12-25, after `ww search` was merged (pull request 158), and answered them together.

QUES-CP: the note names the search. The same day the owner had the memory search taken out of the note (tracker ticket 99) and set the order in which earlier work is looked up: CLAUDE.local.md first, then the tracker, then what sessions said. The note keeps that order (DSGN-DV).

QUES-CO, QUES-CQ, and QUES-CR: the owner took the AI's recommendation to keep what was built and to look again after some use. On the owner's database a search takes about 0.15 seconds (TST-FQ).

Rejected: a note that says nothing about the search, so that Claude searches only when told to. Evidence: the owner's messages of 2026-12-25 in session `dcaf382f`; tracker ticket 126.

### ARD-DK

The first draft named the command `coworker analytics search`. The owner found that too long and asked for `ww search`, with `ww`, the first letters of walter-worker, as the prefix on the command line in place of `coworker`. No program named `ww` was on the owner's machine on 2026-12-25.

The owner wants the name `coworker` gone in the end: the short name is to be `ww` and the full name walter-worker. The word appears 6,613 times in 462 files of the repository at commit `f4fde25`, of which 2,227 are in generated HTML pages, and 398 times in the-super-lab. A data folder, a service, and scheduled jobs on the owner's machine carry the name too. Renaming all of it would touch almost every file and collide with six open pull requests.

So the owner decided that for now `ww` and `coworker` are both names of the same program, and that the full renaming is a separate change for later. The installer links the name `coworker` into two folders, and the feature install-and-uninstall owns those links. The name `ww` is linked and removed the same way (IMPL-DS).

Rejected: `coworker analytics search`, too long to type and to remember. Rejected for now: removing the name `coworker` in this work. Evidence: the owner's messages of 2026-12-25 in session `dcaf382f`.

### ARD-DJ

The owner said that the conversation with Claude and tmux are enough as an interface, and that an interface is not what is missing. The search is therefore a command that the owner and Claude both run. The function behind it can serve a page later without changing the reason for this decision; a page would need a new decision.

Rejected: a search box on the Session history, which is what Orca offers beside its command. It would be built for a place the owner does not look. Evidence: the owner's message of 2026-12-25 in session `dcaf382f`.

### ARD-DI

The owner compared walter-worker with Orca, an open-source program that runs many coding agents, and asked where Orca does better in what the owner cares about. One thing was found: Orca searches the words of past sessions and resumes a session that is found ([Orca's session history](https://github.com/stablyai/orca/blob/main/docs/site/content/docs/agents/session-history.mdx), read on 2026-12-25). walter-worker had the resume command already (ARD-I, DSGN-I) and no search of the words. The owner decided to build the search and to give the resume command with it, as one piece of work, with the specification first.

The reason is in what Claude does today. Asked about earlier work, it runs the memory search, which holds notes and not what happened, and then often reads transcript files with a script (PRD part, Overview).

Rejected: improving the memory search instead. The owner does not yet know whether the memory search is worth keeping, and wants to see the search of words in use first (QUES-CP). Rejected: adding to each session links to its pull request and issue in the same work; it is a separate change to what a session records. Evidence: the owner's messages of 2026-12-25 in session `dcaf382f`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with ARD-DI and ARD-DJ |
| 0.2 | 2026-12-25 | ARD-DK, the name of the command |
| 0.3 | 2026-12-25 | After the review: which questions are open; how the name `ww` is installed |
| 0.4 | 2026-12-25 | ARD-DN: the note names `ww search`; QUES-CO to QUES-CR are answered |
| 0.5 | 2026-12-26 | Moved from part 06 of the analytics-dashboard decision history (ARD-DO) |
| 0.6 | 2026-12-26 | ARD-DP replaces ARD-DJ |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
