---
feature: walter-worker-swarm
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2027-01-02
---

# walter-worker Swarm — Implementation Plan 03: the record of asked models

This is a part of the [implementation plan](walter-worker-swarm-impl-plan.md). It builds the [PRD part on the record](../prd/walter-worker-swarm-prd-call-record.md) as the [design](../design/walter-worker-swarm-design-call-record.md) says (cicidi/walter-worker#277).

## Global Constraints

- No task starts before the documents are reviewed and the test plan stands, as for [asking other models](../decision-history/walter-worker-swarm-decision-history.md#ard-ap).
- What has to be merged first is in the table below. A task that waits for another branch begins with that branch merged into this one, and not with a copy of its changes.
- In each task the tests of its requirements are written first and seen to fail for the right reason.
- The automated tests use stand-ins for the three tools and a home folder of their own. They need no login and no network.
- Each task changes the documents of the parts that it touches in the same pull request. Which ones is named in the task. They are not changed before, because cicidi/walter-worker#275 changes the same files.
- A call that is paid with the OpenAI key is made only in IMPL-AV: few calls, short texts (ARD-AT).

What each task waits for:

| Work that is not merged on 2026-12-28 | Tasks that wait for it | Why |
|---|---|---|
| cicidi/walter-worker#272, branch `feat/272-ask-any-model` | All | Its code is what the record is added to |
| cicidi/walter-worker#275, branch `feat/275-answer-codex` | IMPL-AT, IMPL-AU | It changes `live_sessions` in `live.py`, `fill` in `pages-core.js`, `Card` in `board.py`, and the documents of the web and terminal dashboard |
| cicidi/walter-worker#273, R4, the Live page for OpenCode | One line of IMPL-AV | Sessions of OpenCode have no card before it |

## Acceptance Criteria

- Every requirement from PRD-BD to PRD-BL is met as its line **Met when** says.
- The lines were seen by eye on both sample pages, with one asked model and with four.
- `ruff check` and the full `pytest` run pass.
- `ww ask` behaves as before in everything that the PRD part does not name: its tests from cicidi/walter-worker#272 pass, changed only for the field `call`.

## Execution order

IMPL-AP comes first. After it each call leaves a record, and nobody reads it yet. IMPL-AR makes the records readable as data and takes care that the files do not pile up, so IMPL-AP and IMPL-AR belong in one pull request. IMPL-AQ shares no file with them and can be built beside them; only its last check needs IMPL-AP. IMPL-AS adds what came of an answer; from here on cicidi/walter-worker#279 has what it needs. These four do not touch the dashboard and need not wait for cicidi/walter-worker#275. IMPL-AT and then IMPL-AU bring the lines to the web page and to the terminal, in a second pull request. IMPL-AV tries all of it with real sessions.

## IMPL-AP — `ww ask` writes the record

Status: done 2026-12-28 (4fd14e44)

The thread that keeps everything of the record beside the call, the record file, the lock, the id, the three options, the caller, and the cleaning of the labels and of what comes from a service (DSGN-AC, DSGN-AD, DSGN-AE). `facts.json` gets the field `call`. Each place that refuses or fails a seat says which phrase of PRD-BH applies to it; the review counted 56 in six files. The help text of `ww ask` names the three options and says that `--about` is kept. When IMPL-AN is built before this task, its allowed form gets the three options here.

Two faults are repaired in cicidi/walter-worker#272 and expected from there: a model's name with a character that cannot be written stops the other seats and leaves `facts.json` without its end, and the names of roles in `ask.teams` have no rule. When the first is missing, this task cannot meet PRD-BI.

Depends on: IMPL-AI

Blocks: IMPL-AQ, IMPL-AR, IMPL-AW

Files: a new `src/ww/asks.py`, `src/ww/ask.py`, `src/ww/cli_ask.py`, `src/ww/ask_check.py`, `src/ww/ask_tool.py`, `src/ww/ask_claude.py`, `src/ww/ask_codex.py`, `src/ww/ask_opencode.py`, `scripts/try_ask_tools.py` (that Codex sets the two variables), and tests. Documents: the part on asking other models in the PRD (the fields of `facts.json`, the options, and PRD-AV, which calls this record one that a session cannot avoid; it can still delete the file) and in the design.

Verify: PRD-BD, PRD-BE for the file, PRD-BF except the id of OpenCode, PRD-BH except `broken off`, and PRD-BI are met with stand-ins. Among the tests are one in which each writing hangs and one in which it raises an error that is none of the operating system while another seat still runs. The test of the lock runs on Linux, and on a Mac when one is at hand; DSGN-AE then says so.

## IMPL-AQ — The session of OpenCode

Status: done 2027-01-02 (branch `feat/277-rest`, not merged)

The plugin gives each command the id of the topmost session (DSGN-AD).

Depends on: IMPL-AP

Blocks: IMPL-AV

Files: `.opencode/coworker-analytics/index.ts` and its tests. Documents: walter-worker design, DSGN-N.

Verify: with the real OpenCode, a stand-in service and a home folder of its own, a command of the main session and one of an agent both get the main session's id. The time that this adds to the first and to a later command of a session is measured and written into DSGN-AD. The hooks that the plugin has already work as before.

## IMPL-AR — The table, the import and `ww session asked`

Status: done 2026-12-28 (200a68e7)

The table `asks`; the function that takes in the files, closes a record that was broken off and removes old files; its call in the three imports; and the command that prints (DSGN-AE, DSGN-AF, DSGN-AH). README and the list of features name both commands of this part.

Depends on: IMPL-AP

Blocks: IMPL-AS, IMPL-AT

Files: `src/ww/asks.py`, `src/ww/analytics/db.py`, `src/ww/analytics/auto_import.py`, `src/ww/cli_analytics.py`, `src/ww/cli_session.py`, `README.md`, and tests. Documents: analytics-listener design, DSGN-C and DSGN-E; the [list of features](../../walter-worker/prd/walter-worker-prd-feature-list.md).

Verify: PRD-BJ, PRD-BL, PRD-BE for the database, and `broken off` of PRD-BH are met. A database from before this task gets the table when it is opened. The test that compares the list of features with the README passes.

## IMPL-AS — `ww session asked-note`

Status: done 2026-12-28 (200a68e7)

What came of an answer (DSGN-AH).

Depends on: IMPL-AR

Blocks: IMPL-AV, IMPL-AZ

Files: `src/ww/asks.py`, `src/ww/cli_session.py`, and tests.

Verify: PRD-BK is met.

## IMPL-AT — The lines on the web page

Status: done 2026-12-28 (7846ecff)

The list `asks` for each session, the lines in the page's script, and the two sample sessions (DSGN-AG). A broken-off seat is only shown here; IMPL-AR has the import that writes it. It waits for cicidi/walter-worker#275.

Depends on: IMPL-AR

Blocks: IMPL-AU

Files: `src/ww/asks.py`, `src/ww/dashboard/live.py`, `src/ww/dashboard/static/app/pages-core.js`, its style sheet, `src/ww/dashboard/look_sample.py`, and tests in `tests/python/` and `tests/browser/`. Documents: web-dashboard design (the fields of a session, the order and the open card), ui design DSGN-G.

Verify: PRD-BG is met on the web page, in a browser, with a clock that counts and a line that changes by itself. A session with a running model is not redrawn each second. The owner is shown the sample page before the pull request is opened (QUES-AD).

## IMPL-AU — The lines in the terminal

Status: done 2026-12-28 (5ea6c85d)

The same lines on the cards of `ww dashboard` and in `ww dashboard look` (DSGN-AG). It waits for cicidi/walter-worker#275.

Depends on: IMPL-AT

Blocks: IMPL-AV

Files: `src/ww/tui/board.py`, and tests in `tests/tui/`. Documents: terminal-dashboard design, DSGN-EC.

Verify: PRD-BG is met in the terminal. A folded card that waits, with four running models, shows its question and all its answers in a window of 24 lines when no other line of the card is longer than usual. In the narrowest card that the terminal draws, a line with a long model and a role of 40 characters still shows its state.

## IMPL-AV — Tried with real sessions

Status: todo

First the installed program and the running dashboard are brought up to date. Then one session of Claude Code and one interactive session of Codex each ask two seats, one of which is switched off, with short texts. For Codex the id in the record is compared with the id of its card, because only `codex exec` was tried before. A third call is ended with KILL; it uses a stand-in or a seat of Claude Code, not the paid key, because the tool runs on and nobody reads its answer. The card is looked at on the web page and in the terminal, and `ww session asked` is run afterwards. When the Live page shows sessions of OpenCode by then, one of them does the same; otherwise that is written into cicidi/walter-worker#273.

Depends on: IMPL-AQ, IMPL-AS and IMPL-AU

Blocks: none

Files: none, except results in the test plan and the marks in the design.

Verify: the acceptance list of cicidi/walter-worker#277 is met, point by point, with the day and the versions written down.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: IMPL-AP to IMPL-AV (cicidi/walter-worker#277) |
| 0.2.0 | 2026-12-28 | After the review by Fable (ARD-BB): the thread and the lock in IMPL-AP, what is expected from cicidi/walter-worker#272, the README in IMPL-AR, the interactive Codex and the KILL without the paid key in IMPL-AV |
| 0.3.0 | 2026-12-28 | IMPL-AP, IMPL-AR and IMPL-AS are built |
| 0.4.0 | 2026-12-28 | IMPL-AT and IMPL-AU are built, with cicidi/walter-worker#272 and cicidi/walter-worker#275 merged into the branch before they were on master (the lead). Their tests were written together with the code, and then seen to fail on the source before it |
| 0.4.1 | 2026-12-28 | IMPL-AP and IMPL-AS block the first and the fourth task of the [team of models](walter-worker-swarm-impl-plan-04-model-team.md) |
| 0.5.0 | 2027-01-02 | IMPL-AQ is built and tried with the real OpenCode 1.19.5 (cicidi/walter-worker#273 is merged). A lock that is no plain file counts as gone, so the import closes its seat |
