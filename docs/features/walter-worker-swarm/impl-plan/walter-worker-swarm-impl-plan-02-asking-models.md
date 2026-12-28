---
feature: walter-worker-swarm
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker Swarm — Implementation Plan, part 02 (asking other models)

This is a part of the [implementation plan](walter-worker-swarm-impl-plan.md). It builds the [PRD part on asking other models](../prd/walter-worker-swarm-prd-asking-models.md) as the [design part](../design/walter-worker-swarm-design-asking-models.md) says. The words seat, provider, level and check are explained in the PRD part. A stand-in is a small program or server that takes the place of a real one in a test.

## Global Constraints

- No task starts before the review of each document is answered and the test plan stands ([ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap), [ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)). The tasks below name the requirements they meet; the names of the cases are added to `Verify` when the test plan is there.
- A call that is paid with the OpenAI key is made only to test the feature with the real program: few calls, short texts (ARD-AT).
- In each task the tests of its requirements are written first and seen to fail for the right reason.
- The automated tests start stand-ins for `claude`, `codex` and `opencode` and fetch the list from a prepared file. They need no network, no login and none of the three programs.
- Nothing changes a setting of the user's tools, and nothing logs in, asks for a key or keeps one.
- `ww task run` behaves as before.
- Files of the dashboard, `src/ww/dashboard/` and `src/ww/tui/`, are not changed.
- New code goes under `src/ww/` with tests under `tests/python/`, and passes `ruff` and `pytest` before it is committed.

## Acceptance Criteria

- Every requirement from PRD-AL to PRD-AX is met as its line **Met when** says.
- The trials with the real programs (IMPL-AK) are done and written down, each with the version of the tool and the number of calls.
- QUES-S and QUES-T of the [design](../design/walter-worker-swarm-design.md#open-questions) are answered.
- `ruff check` and the full `pytest` run pass.

## Execution order

IMPL-AB comes first, because everything reads the settings. IMPL-AC, IMPL-AD and IMPL-AE follow in any order; they share no file. The three adapters, IMPL-AF, IMPL-AG and IMPL-AH, need IMPL-AD and IMPL-AE and can be done side by side. IMPL-AI puts them together to the command, and IMPL-AJ lists the models with what the adapters know. IMPL-AK tries all of it with the real programs. IMPL-AL comes last and tells the user.

## IMPL-AB — Seats, teams and switches in the settings

Status: todo

The four keys of DSGN-S with objects as a new type, the reading that puts seats and teams together name by name, and the rule that a broken value stops the command. One function turns a name of the command line into a seat or a reason, and one says which entry switches a seat off.

Depends on: none

Blocks: IMPL-AC, IMPL-AD, IMPL-AE

Files: `src/ww/settings.py`, a new `src/ww/seats.py`, and their tests.

Verify: PRD-AM and PRD-AX are met as far as the settings and the names go; `ww config show` and `ww config set` work with the new keys; the existing tests of the settings pass unchanged.

## IMPL-AC — `ww team show`

Status: todo

Prints a team as data (DSGN-S).

Depends on: IMPL-AB

Blocks: IMPL-AL

Files: a new `src/ww/cli_ask.py`, its line in `src/ww/cli.py`, and tests.

Verify: PRD-AW is met, with a project of the catalog, a worktree of it, and a folder that is in no project.

## IMPL-AD — The list of models

Status: todo

Fetching, keeping and comparing the list, its age, and the newest model of a family (DSGN-X).

Depends on: IMPL-AB

Blocks: IMPL-AF, IMPL-AG, IMPL-AH

Files: a new `src/ww/model_list.py`, and tests with a prepared list.

Verify: PRD-AT and PRD-AU are met for the list itself: its age, a failed fetch, a broken answer, new and gone models, and the settings file unchanged.

## IMPL-AE — Starting and ending the programs

Status: todo

One place that starts a program with a text on standard input, ends it with everything it started, and can end all running ones at once; and the one that prepares the text (DSGN-Y). `_wait` of `ww task run` moves there or is used from there, without a change in what it does.

Depends on: IMPL-AB

Blocks: IMPL-AF, IMPL-AG, IMPL-AH

Files: a new `src/ww/ask.py`, `src/ww/tasks.py` where it is shared, and tests that start real child processes.

Verify: after a time limit, after Ctrl-C and after TERM no started process is left; a text with a key reaches the stand-in without it; the tests of `ww task run` pass unchanged.

## IMPL-AF — The adapter of Claude Code

Status: todo

`check` and `ask` as in DSGN-T and DSGN-U.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_claude.py`, and tests.

Verify: PRD-AO, PRD-AP and PRD-AR are met for this tool against stand-ins. Besides, the real program is run against the stand-in service of the trial, with a text that names a file in every way PRD-AO lists; the request holds none of its content. This run is by hand and costs nothing.

## IMPL-AG — The adapter of OpenCode

Status: todo

`check` and `ask` as in DSGN-T and DSGN-V.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_opencode.py`, and tests.

Verify: as in IMPL-AF, for OpenCode; and there is one request, not two, for one text.

## IMPL-AH — The adapter of Codex

Status: todo

`check` and `ask` as in DSGN-T and DSGN-W, with the catalog that names no tools.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_codex.py`, and tests.

The trials of DSGN-W were made with Codex 0.154.0. The task begins by repeating them against the stand-in service with the installed version.

Verify: as in IMPL-AF, for Codex. The stand-in service also asks for commands, files, a patch and a subagent, and each is refused as an unsupported call and not by the sandbox. A router in `config.toml` gets nothing. An `AGENTS.md` in Codex's folder is named by the check.

## IMPL-AI — `ww ask`

Status: todo

The command with its steps in DSGN-R: the check of all seats, the answers, `facts.json`, the exit codes, the offline machine and the sandbox of Codex (DSGN-Y, DSGN-Z).

Depends on: IMPL-AF, IMPL-AG and IMPL-AH

Blocks: IMPL-AJ, IMPL-AK

Files: `src/ww/ask.py`, `src/ww/cli_ask.py`, and tests.

Verify: PRD-AL, PRD-AN, PRD-AP, PRD-AQ, PRD-AR and PRD-AV are met with stand-ins for the three programs, and PRD-AX and PRD-AU for what the check says.

## IMPL-AJ — `ww models`

Status: todo

The list as a table and as data, with what this machine can use (DSGN-X).

Depends on: IMPL-AI

Blocks: IMPL-AK

Files: `src/ww/cli_ask.py`, `src/ww/model_list.py`, and tests.

Verify: PRD-AS is met, also with a tool that is missing, one without a login and one that does not answer; `--refresh` on an offline machine fetches nothing.

## IMPL-AK — Trials with the real programs

Status: todo

With an invented, harmless text and the cheapest model that proves the point: one seat of each tool in one call; for each tool a text that asks for a file with an invented word outside the folder; and the same call from inside a real session of Claude Code, of Codex and of OpenCode. The owner's settings are not changed. A tool without a login is not tried, and the report says so (QUES-U).

Depends on: IMPL-AI and IMPL-AJ

Blocks: IMPL-AL

Files: a record under `docs/features/walter-worker-swarm/raw/research/`, and the design where a fact was UNKNOWN.

Verify: the parts of PRD-AL, PRD-AO and PRD-AV that ask for the real programs are met, or are reported as open with the reason; QUES-S and QUES-T have their answers.

## IMPL-AL — Telling the user

Status: todo

The commands and settings in the README; a row and a picture in the list of features; the new keys in the settings document of core-cli; and memory-platform's sentence on `llm.provider: off`, which then has one more effect.

Depends on: IMPL-AC and IMPL-AK

Blocks: none

Files: `README.md`, `scripts/feature_pictures.py`, `pic/features/`, and the documents of [walter-worker](../../walter-worker/prd/walter-worker-prd-feature-list.md), [core-cli](../../core-cli/design/core-cli-design.md) and [memory-platform](../../memory-platform/design/memory-platform-design.md).

Verify: the test that compares the list of features with the README and the pictures passes; `run_spec_checks.py` has no new finding.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | IMPL-AB to IMPL-AL (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | `ww team show`; the order of ARD-AT; no lasting rule for Codex |
