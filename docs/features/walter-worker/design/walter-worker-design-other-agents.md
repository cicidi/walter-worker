---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker — Design: agents beside Claude Code

This is a part of the [parent design](walter-worker-design.md). It meets the [PRD part on agents beside Claude Code](../prd/walter-worker-prd-other-agents.md). What is said of Codex was tried with version 0.154.0, and of OpenCode with 1.19.5.

## Problem Statement

Claude Code loads `CLAUDE.md` and `CLAUDE.local.md`. Codex loads `AGENTS.md` and neither of the two ([its documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md)). A project with rules for Claude Code alone therefore had none in Codex, and a session there did not know its feature's context. OpenCode loads `AGENTS.md` too and not `CLAUDE.local.md`, and it runs none of the hooks that hold the rules in the other two.

## Goals and Non-goals

The rules reach both agents without a second copy. Rules for all projects of a user are not covered: Codex reads those from `~/.codex/AGENTS.md`, which is the user's file, and walter-worker does not write it.

## Design

### DSGN-M — The rules of a project

This implements PRD-AA. It is what is built today; [DSGN-P](walter-worker-design-project-files.md#dsgn-p) replaces the table when its plan is carried out.

| File | Holds | Read by Claude Code | Read by Codex |
|---|---|---|---|
| `AGENTS.md` | The shared rules, in the repository | Through the line in `CLAUDE.md` | By itself |
| `CLAUDE.md` | The one line `@AGENTS.md` | By itself | No |
| `CLAUDE.local.md` | The user's private rules and the active feature, not in the repository | By itself | From the hook at the start of a session |

walter-worker's own repository is laid out this way. In a user's project walter-worker still writes no `CLAUDE.md` ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-F): when `ww init` finds a `CLAUDE.md` and no `AGENTS.md`, it prints the command that makes the two files, and the user decides.

The hook `on-session-start.sh` knows Codex by `in_codex` in `feature_gate.py`: a call names its turn, and at the start of a session the name of the session's file begins with `rollout-`. In a project of the catalog it then does three things:

- It puts the text of the project's `CLAUDE.local.md` first in what it tells the model. After 12,000 characters it stops and says that the rest is in the file.
- When there is a `CLAUDE.md` and no `AGENTS.md`, it tells the model to read `CLAUDE.md` before it changes anything.
- It leaves out the warning about the `CLAUDE.local.md` of a parent folder, because Codex loaded none.

Codex shortens what a hook says to about 2,500 tokens and drops the middle. The hook's entry in `hooks/hooks.json` therefore sets `additionalContextLimit` to 12,000. Claude Code 2.1.349 accepts the entry and ignores that key.

### DSGN-N — The plugin inside OpenCode

This implements PRD-AB and PRD-AC, and in OpenCode the checks of [feature-system](../../feature-system/design/feature-system-design.md) DSGN-G and DSGN-S.

OpenCode starts the plugin in `.opencode/coworker-analytics/` inside its own process. `index.ts` is the only file that knows OpenCode's names. It turns what happens into the data that a hook of Claude Code gets, and `hook-scripts.ts` starts the script of that hook.

| In OpenCode | Script | What the plugin does with the answer |
|---|---|---|
| `tool.execute.before`, for a tool that changes files, `bash`, or a tool named after a pull request | `on-pre-tool.sh` | Throws the refusal, which ends the call and reaches the model. It keeps a note for `tool.execute.after`, which puts it behind the output of the session's next tool that succeeds |
| `command.execute.before`, for the command `pr-mode` | `on-user-prompt.sh` | Shows the answer as a notice and stops the command (feature-system DSGN-R) |
| `shell.env`, before each command of the shell tool or of a `!` line | None | Puts the id of the session at the top into `WW_OPENCODE_SESSION`, where `ww ask` looks for its caller ([walter-worker-swarm](../../walter-worker-swarm/design/walter-worker-swarm-design-call-record.md) DSGN-AD). A terminal that the user opens names no session and gets nothing, and so does every command while walter-worker is off in OpenCode |
| `experimental.chat.system.transform`, before each request to the model | `on-session-start.sh` | Adds the text to the system prompt. The text is added every time, so it is still there after OpenCode shortened the conversation. The script runs once for a session, and again when a `CLAUDE.local.md` of its folder or of one above changed, for example because a feature was activated |

**What the start tells.** It is the text of DSGN-M with three differences. OpenCode reads `CLAUDE.md` when there is no `AGENTS.md`, so it is not told to. No automatic handoff is promised, because none is written when a session of OpenCode ends. A line for the user, such as the result of the health check, is not shown.

**Subagents.** A subagent of OpenCode is a session with a parent. Its calls are checked under the id of the session at the top, so that session's PR mode holds for it. It gets no text at its start, because the text says to ask the user and to write a handoff. The request that only names the session gets none either. When OpenCode does not say within 3 seconds whether a session has a parent, the session gets no text and cannot switch the PR mode, and OpenCode is asked again the next time. Its calls are still checked, under its own id.

**A stopped call.** OpenCode makes an edit also when the user stopped the session while the script ran. The plugin hears of the stop as the event `session.error` with the name `MessageAbortedError`. It then ends the script and throws, so the edit is not made. The user's next message is not touched by it.

**Little recorded.** The scripts record nothing of what is said and done in OpenCode, because its sessions come from its own database ([analytics-listener](../../analytics-listener/design/analytics-listener-design.md) QUES-S). Three things are kept: the log of changed files, which the gate reads itself, and for the Live page the state of the session and its process (web-dashboard [DSGN-EH](../../ui/features/web-dashboard/design/web-dashboard-design-live-opencode.md#dsgn-eh)). The part of the plugin that has these two written is a file of its own. The plugin does not wait for it, and the rules here hold whatever goes wrong in it.

**The import after a turn.** The sessions come from OpenCode's own database, and until 2027-01-01 nothing read it but a hand-run `ww analytics once`. The plugin now starts `ww analytics import-session` with `agent: opencode` when a session of the user's ends a turn (`session.idle`; `after-turn.ts`), detached as the summary on quit is, and the importer reads every session of OpenCode that changed since the last import ([analytics-listener](../../analytics-listener/design/analytics-listener-design.md) DSGN-C). Turns that end within ten seconds share one import, each import replaces the timer of the one before so a late timer cannot start an import inside a newer gap, and one still owed when OpenCode quits is started by `dispose`. A subagent's turn is its parent's and starts nothing. When the program is not built, nothing is started.

**Never in the way.** No failure leaves the plugin; only a refusal does. A script has 60 seconds. After that it is stopped with everything it started, and the work goes on as if it had said nothing. The edit gate waits up to 33 seconds for a checkout that is new, so a patch into two new worktrees can take longer than 60 and then goes on unchecked. It is stopped too when OpenCode ends, also when OpenCode is killed. When the program is not built, or `opencode.enabled` in `~/.ww/coworker.yaml` is not on, no script is started. The switch is read each time, so it holds at once.

**The mark.** `mark.ts` leaves a mark when the plugin is loaded, and `ww check` compares it with the last use of OpenCode ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design-health-check.md) DSGN-O).

### DSGN-O — A feature works in both agents

This implements PRD-AD. The specification of a feature says what a session of Codex gets, in the clause that says it for Claude Code or in one beside it. What Codex does not allow stands there with the reason and the version it was seen in. The review of a feature asks for it. The first clause written this way is [DSGN-EG](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg) of the web dashboard.

## Test Strategy

PRD-AD is a rule for documents and is checked in the review of each feature. TST-AH of the [test plan](../test-plan/walter-worker-test-plan.md) covers OpenCode, and TST-AG covers Codex. Codex itself needs an account or a stand-in for the model, so the last part is done by hand.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A line `@file` inside `CLAUDE.local.md` is not taken in by Codex | None; the model sees the line and can read the file |
| Codex renames its session files, and the hook takes it for Claude Code | The calls are still recognized by their turn; the start then lacks the private file |
| OpenCode changes its plugin interface; its documentation already describes another one | Only `index.ts` knows the interface. A plugin that OpenCode does not load checks nothing, and `ww check` says so |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-M (cicidi/walter-worker#251) |
| 0.2.0 | 2026-12-28 | DSGN-N: OpenCode (cicidi/walter-worker#273) |
| 0.2.1 | 2026-12-28 | DSGN-N: only the command switches the PR mode; the text follows a changed `CLAUDE.local.md`; unknown sessions; 60 seconds |
| 0.2.2 | 2026-12-28 | DSGN-N: a call that the user stops is not made; what 60 seconds do not cover |
| 0.2.3 | 2026-12-28 | DSGN-N: the mark for `ww check` (cicidi/walter-worker#285) |
| 0.3.0 | 2026-12-28 | DSGN-O (cicidi/walter-worker#275) |
| 0.3.1 | 2026-12-28 | DSGN-N: the state and the process of a session are kept for the Live page (cicidi/walter-worker#273) |
| 0.3.2 | 2026-12-28 | DSGN-M: DSGN-P will replace the table (cicidi/walter-worker#286) |
| 0.3.3 | 2027-01-01 | DSGN-N: the import after a turn (`after-turn.ts`) |
| 0.3.4 | 2027-01-02 | DSGN-N: `shell.env` gives a command the session at the top (cicidi/walter-worker#277) |
| 0.3.5 | 2027-01-02 | DSGN-N: the gap timer is replaced by each import (cicidi/walter-worker#520) |
