---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Implementation Plan, part 08 (sessions of OpenCode on the Live page)

This is a part of the [implementation plan](web-dashboard-impl-plan-02-live-sessions.md). It builds the [design part on OpenCode](../design/web-dashboard-design-live-opencode.md). Issue cicidi/walter-worker#273.

## Global Constraints

The work starts when cicidi/walter-worker#275 is merged, because that rewrites the same parts of `src/ww/dashboard/live.py` and `answers.py`. The cases TST-IA to TST-IZ of the [test plan part](../test-plan/web-dashboard-test-plan-live-opencode.md) are written before the code. No test uses the user's OpenCode, its settings or its login: each has a home folder of its own, and a stand-in for the model service. Nothing may delay or stop OpenCode, and no failure of the new code may switch off the edit gate or the PR mode.

## Acceptance Criteria

In a real OpenCode the card goes through working, waiting, idle and ended, on the web page and in `ww dashboard`. A session with subagents has one card. After `kill -9` the card says ended at the next look. A background call of walter-worker makes no card. A command and an edit are allowed and refused from the card, and each case under "In the terminal only" of DSGN-EK sends nothing.

## Execution order

IMPL-EL shows the card and is useful alone. IMPL-EM and IMPL-EN go into one pull request, so that no door is open that no card uses.

## IMPL-EL — The state record and the card

**状态：** 已完成 2026-12-28（分支 `feat/273-opencode-live`，未合并）

A new file `live.ts` in the plugin gets the events and hands them to a new script beside the other hooks; `index.ts` loads it so that its errors stay in it (DSGN-EJ, "A failure stays in here"). `record_state` no longer leaves OpenCode out (DSGN-EH). The script also writes the record of the process. The plugin keeps the rules for subagents, the kinds of start and sessions that were left (DSGN-EI). `live.py` checks the process of an OpenCode session as it does for Codex. The page and `ww dashboard` show the mark `OpenCode`, and a waiting card says "answer in the terminal".

These texts change with the code: analytics-listener QUES-S and the test in `tests/hooks/opencode-record.bats` that a session leaves no folder; DSGN-N of walter-worker, "Nothing recorded"; the third limit in DSGN-J; the line on OpenCode in `README.md`; and the design of the terminal dashboard.

**依赖：** cicidi/walter-worker#275

**挡住：** IMPL-EM

**完成标准：** TST-IA to TST-IK pass. The first four sentences of the acceptance criteria, tried by hand in a real OpenCode 1.19.5 and covered by tests with recorded events. With a `live.ts` that throws at load, that has a syntax error, or that is missing, an edit without a feature and a `gh pr create` in the PR mode `ask` are still refused. The tests for Claude Code and Codex pass unchanged.

## IMPL-EM — The door

**状态：** 已完成 2026-12-28（分支 `feat/273-opencode-live`，未合并）

A file `door.ts`, which `live.ts` loads, opens the socket under the conditions of DSGN-EJ, gives out the open requests, and passes on `once` and `reject`. It keeps the arguments of `bash` calls, and removes sockets of processes that are gone. The state record holds the name of the socket.

**依赖：** IMPL-EL

**挡住：** IMPL-EN

**完成标准：** TST-IL to TST-IR pass. In a real OpenCode, an answer reaches the request with its id, and a wrong, used or late id changes nothing. There is no door outside tmux, in `serve`, with an unknown version, or with a folder that is a link or belongs to another user. `always`, a text, an extra field, a line that is too long and a line that is no JSON are refused. The edit gate and the PR mode still refuse when the door throws.

## IMPL-EN — Answer from the card

**状态：** 已完成 2026-12-28（分支 `feat/273-opencode-live`，未合并）

A new module checks the socket, asks the door, and gives the question, the answers, the command, the mark, the flag and the id in the form of `answers.py` (DSGN-EK). `answer` in `live.py` finds the pane from the recorded process and sends the id in place of a key. The page and `ww dashboard` say on the button what a rejection takes with it. The sentence "Sessions of OpenCode are not answered" in the answers PRD changes.

**依赖：** IMPL-EM

**挡住：** 无

**完成标准：** TST-IS to TST-IZ pass. Each row of the table in DSGN-EK is allowed and refused from the web page and from `ww dashboard` in a real OpenCode. Each case under "In the terminal only" sends nothing. Another machine gets neither the command nor the mark.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with IMPL-EL to IMPL-EN (cicidi/walter-worker#273) |
| 0.2.0 | 2026-12-28 | Allow and refuse only, in a tmux window; a file of its own for the new code; IMPL-EM and IMPL-EN in one pull request (ARD-EB, ARD-EC) |
| 0.2.1 | 2026-12-28 | The cases TST-IA to TST-IZ in the acceptance of each task |
| 0.3.0 | 2026-12-28 | IMPL-EL to IMPL-EN are built; the door stands in a file of its own |
