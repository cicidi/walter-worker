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

The work starts when cicidi/walter-worker#275 is merged, because that rewrites the same parts of `src/ww/dashboard/live.py` and `answers.py`. Its cases go into the test plan before the code is written. No test uses the user's OpenCode, its settings or its login: each has a home folder of its own, and a stand-in for the model service. Nothing may delay or stop OpenCode.

## Acceptance Criteria

In a real OpenCode the card goes through working, waiting, idle and ended, on the web page and in `ww dashboard`. A session with subagents has one card. After `kill -9` the card says ended at the next look. A background call of walter-worker makes no card.

## Execution order

IMPL-EL shows the card and is useful alone. IMPL-EM and IMPL-EN add the answers and wait for the owner's yes (QUES-CX).

## IMPL-EL — The state record and the card

**状态：** 未开始

The plugin sends its events to a new script beside the other hooks, and `record_state` no longer leaves OpenCode out (DSGN-EH). The script also writes the record of the process. The plugin keeps the rules for subagents, `opencode run` and sessions that were left (DSGN-EI). `live.py` checks the process of an OpenCode session as it does for Codex. The page and `ww dashboard` show the mark `OpenCode`, and a waiting card says "answer in the terminal".

These texts change with the code: analytics-listener QUES-S and the test in `tests/hooks/opencode-record.bats` that a session leaves no folder; DSGN-N of walter-worker, "Nothing recorded"; the third limit in DSGN-J; the line on OpenCode in `README.md`; and the design of the terminal dashboard.

**依赖：** cicidi/walter-worker#275

**挡住：** IMPL-EM

**完成标准：** The acceptance criteria above, tried by hand in a real OpenCode 1.19.5 and covered by tests with recorded events. The tests for Claude Code and Codex pass unchanged.

## IMPL-EM — The door

**状态：** 未开始

The plugin opens the socket, answers the three questions of DSGN-EJ, and removes sockets of processes that are gone. It checks the label of an answer, the running turn and the last prompt right before it passes something on. The state record names the socket.

**依赖：** IMPL-EL, QUES-CX

**挡住：** IMPL-EN

**完成标准：** In a real OpenCode, an answer reaches the request with its id. A wrong, used or late id changes nothing. A prompt keeps the agent `plan`. Without the inner part `_client`, OpenCode and the states work on and the door says that it cannot.

## IMPL-EN — Answer from the card

**状态：** 未开始

A new module asks the door and gives the question, the answers, the mark and the flag in the form of `answers.py` (DSGN-EK). `answer` in `live.py` asks again, compares the mark and sends the id; it needs no pane for OpenCode. The page and `ww dashboard` name the agent on the line and say what a rejection takes with it. The sentence "Sessions of OpenCode are not answered" in the answers PRD goes.

**依赖：** IMPL-EM

**挡住：** 无

**完成标准：** Each row of the first table in DSGN-EK is answered from the web page and from `ww dashboard` in a real OpenCode. Each case under "In the terminal only" sends nothing. Another machine gets neither the command nor the arguments.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with IMPL-EL to IMPL-EN (cicidi/walter-worker#273) |
