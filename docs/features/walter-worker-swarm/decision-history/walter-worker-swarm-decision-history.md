---
feature: walter-worker-swarm
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Decision History

Decisions about the tech lead and the worktree team. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. "The owner" is the person who owns this repository; the dates are the days the owner said it in the working session. ARD-K is the exception: it is the author's proposal and waits for the owner (design QUES-I).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-K | 2026-12-25 | Proposed by the author, not yet confirmed by the owner (design QUES-I): the first version builds the tasks IMPL-A to IMPL-I of the implementation plan. Reopening sessions from the page waits; whether a terminal version is built is design QUES-H. |
| ARD-J | 2026-12-25 | Recent sessions come first and are listed newest first. The brief shows a window of the last days; a search looks at that window and widens only when it finds nothing. The length of the window and the steps of widening are design QUES-B; 10 days is used until it is answered. |
| ARD-I | 2026-12-25 | A worktree lead is started inside tmux, in teammate mode `auto`, with the task tools switched on through `--settings`. The owner's tmux restore script skips every tmux server but the everyday one. |
| ARD-H | 2026-12-25 | There are two layers. A tech lead, above, is a plain session with a skill, started in a tech-lead folder of its own; it reaches other sessions with Claude Code's messages between sessions and keeps no state of its own. Below it, each checkout has its own team. |
| ARD-G | 2026-12-25 | One lead manages one checkout of one project, never several. |
| ARD-F | 2026-12-16 | Parallel work inside a checkout uses Claude Code's agent teams. Confirmed again on 2026-12-25. |
| ARD-E | 2026-12-16 | No three-dimensional hive view. Listing the workers in one session is enough. |
| ARD-D | 2026-12-16 | No account per worker of time, tokens and quality. |
| ARD-C | 2026-12-16 | No automation of terminal windows and tabs. The owner opens them by hand. |
| ARD-B | 2026-12-16 | All sessions of a checkout share its folder and branch. No checkout per worker. |
| ARD-A | 2026-12-16 | Whatever Claude Code does itself is used as it is. walter-worker adds only a thin layer on top. |

## Evidence Appendix

### ARD-K — First version is the read side

**Status.** The author's proposal. The owner stated the goal below; the cut was inferred from it.

**Reason.** The owner asked on 2026-12-25 for the specs to be finished and the work merged, and stated the goal as: the tech lead can manage all sessions, and the dashboard shows what every working session is doing. Reading comes before writing in every plan of this project, and the read side already meets that goal. **Rejected:** building the terminal version first (only a mock was asked for); letting the page run commands that reopen sessions (the dashboard's own rule is that it offers the command and never runs it, analytics-dashboard PRD-K).

### ARD-J — Recent first

**Reason.** The owner said on 2026-12-25 that the tech lead should put the sessions of the last days first and widen the search only when they hold nothing, with results by session from newest to oldest. The owner named both "a week" and "10 days"; 10 is used until QUES-B is answered. **Rejected:** searching everything every time (658 sessions were in the analytics database on 2026-12-25, counted with a query of `~/.coworker/analytics/analytics.db`, and old ones drown the current work).

### ARD-I — Lead inside tmux, mode auto, task tools on

**Reason.** Test run 2 showed that a lead started inside tmux splits its own window and starts no second tmux server, and that the shared task list works once `CLAUDE_CODE_ENABLE_TODO_TOOLS` is passed in `--settings`. Test run 1 showed that a lead outside tmux in mode `tmux` starts a second server, in which the owner's restore script reopened 15 saved sessions. Mode `auto` never starts a second server: outside tmux it runs teammates inside the lead's process. The guard line was added to `~/.tmux/scripts/restore_on_start.sh` on 2026-12-25 and tested. Source: `../raw/research/2026-12-25-agent-teams-field-test.md`; [task tool availability](https://code.claude.com/docs/en/tools-reference.md#task-tool-availability). **Rejected:** mode `tmux` outside tmux (the second server); exporting the variable in the shell (the official page says split-pane teammates do not inherit it).

### ARD-H — Two layers, disposable tech lead

**Reason.** The owner wants one place that manages several projects, each with several features, each with several sessions, and wants to be able to start a new tech lead at any time (2026-12-25). An agent team cannot be that place: it lives in one folder, ends with its lead, and cannot be found again after the lead is resumed (test run 1). Messages between sessions work across folders: in test run 3 a tech lead in one folder instructed a lead in another, which asked its two teammates and answered. **Rejected:** one large team under the tech lead (teammates cannot work in another folder); a tech lead that remembers (its context fills, and a second tech lead would know nothing).

### ARD-G — One lead, one checkout

**Reason.** In test run 3 the lead reported that the tool that starts a teammate has no working-folder parameter, and the team's record showed the same folder for every member. A session has one team, and teammates cannot start teams of their own ([official page](https://code.claude.com/docs/en/agent-teams.md), Limitations). The owner accepted this on 2026-12-25. **Rejected:** telling a teammate to change folder by itself (it would not load that folder's `CLAUDE.md` at start).

### ARD-F — Agent teams inside a checkout

**Reason.** The owner chose the official feature over the open-source orchestrators surveyed in `../raw/research/2026-12-16-swarm-landscape-and-value.md`, and confirmed it on 2026-12-25 after seeing its limits. Teammates load the checkout's `CLAUDE.md` and `CLAUDE.local.md` (test run 3), which is what the owner asked for. **Rejected:** plain subagents (they report only to the session that started them and the owner cannot talk to one directly); a third-party orchestrator.

### ARD-E — No hive view

**Reason.** The owner, 2026-12-16: not needed, a list in one session is enough. **Rejected:** the three-dimensional beehive of the first request.

### ARD-D — No account per worker

**Reason.** The owner, 2026-12-16: if the sessions share the work out among themselves and finish it, there is nothing to track per worker. **Rejected:** the ledger of the first request (worker, session, tmux name, time, tokens, quality).

### ARD-C — No terminal automation

**Reason.** The owner, 2026-12-16: opening a tab by hand is fine, and nothing more than needed should be built now. **Rejected:** scripts that open WezTerm or iTerm2 tabs.

### ARD-B — One folder and branch per checkout

**Reason.** The owner, 2026-12-16: all workers share the lead's folder; it is enough that the lead shares the work out clearly. Agent teams give teammates no checkout of their own either. **Rejected:** a checkout per worker with a merge step (the first request).

### ARD-A — Native first

**Reason.** The owner, 2026-12-16: what Claude Code does itself is used. The survey found that general orchestration is being taken over by the vendor's own features, so a thin layer has less to lose. **Rejected:** building an orchestrator.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | ARD-A to ARD-K |
