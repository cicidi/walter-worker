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

Whether the design works at all was tried before this plan was carried out: two short real calls for each tool on 2026-12-28, and the trials with Codex 0.180.0 (design QUES-S).

## Global Constraints

- No task starts before the review of each document is answered and the test plan stands ([ARD-AP](../decision-history/walter-worker-swarm-decision-history.md#ard-ap), [ARD-AT](../decision-history/walter-worker-swarm-decision-history.md#ard-at)). The owner answered the questions that blocked on 2026-12-28 ([ARD-AX](../decision-history/walter-worker-swarm-decision-history.md#ard-ax)). The tasks below name the requirements they meet; the [part of the test plan](../test-plan/walter-worker-swarm-test-plan-asking-models.md#traceability) says which cases show each requirement.
- A call that is paid with the OpenAI key is made only to test the feature with the real program: few calls, short texts (ARD-AT).
- In each task the tests of its requirements are written first and seen to fail for the right reason.
- The automated tests start stand-ins for `claude`, `codex` and `opencode` and fetch the list from a prepared file. They need no network, no login and none of the three programs.
- Nothing changes a setting of the user's tools, except the one file of PRD-BC that `ww setup` writes after its question. No test and no trial writes it into the user's own settings folder. Nothing logs in, asks for a key or keeps one.
- `ww task run` behaves as before.
- Files of the dashboard, `src/ww/dashboard/` and `src/ww/tui/`, are not changed.
- New code goes under `src/ww/` with tests under `tests/python/`, and passes `ruff` and `pytest` before it is committed.

## Acceptance Criteria

- Every requirement from PRD-AL to PRD-AX, and PRD-BC, is met as its line **Met when** says. Where PRD-AV names something that a stand-in is enough for, the stand-in counts.
- The first pull request needs all of this except PRD-BC, which IMPL-AN meets.
- The trials with the real programs (IMPL-AK) are done. The design part names, for each tool, the version they were made with, the day and the number of calls; so the proof is in the repository and not only in the folder `raw/`, which git ignores.
- QUES-T of the design is answered.
- `ruff check` and the full `pytest` run pass.

## Execution order

IMPL-AB comes first, because everything reads the settings. IMPL-AC, IMPL-AD and IMPL-AE follow in any order; they share no file. IMPL-AE needs nothing of IMPL-AB and can begin with it. IMPL-AI and IMPL-AJ add their commands to the two files that IMPL-AC began, one after the other. The three adapters, IMPL-AF, IMPL-AG and IMPL-AH, need IMPL-AD and IMPL-AE and can be done side by side. IMPL-AI puts them together to the command, and IMPL-AJ lists the models with what the adapters know. IMPL-AK tries all of it with the real programs, and IMPL-AL tells the user. These tasks make one pull request. IMPL-AN, the rule for Codex, comes after it with a pull request of its own, so that nothing waits for it. Until then Codex asks at each call.

## IMPL-AB — Seats, teams and switches in the settings

Status: done 2026-12-28 (53265abc)

The four keys of DSGN-S with objects as a new type, the reading that puts seats and teams together name by name, and the rule that a broken value stops the command. One function turns a name of the command line into a seat or a reason; it gets the list of models as an argument, because the rule for `@` needs it, and works without one. Another says which entry switches a seat off. The remarks of the settings get the key and the file as data. The help of `llm.provider` says what `off` does to `ww ask`.

Depends on: none

Blocks: IMPL-AC, IMPL-AD

Files: `src/ww/settings.py`, a new `src/ww/seats.py`, and their tests.

Verify: PRD-AM and PRD-AX are met as far as the settings and the names go; `ww config show` and `ww config set` work with the new keys; the existing tests of the settings pass unchanged.

## IMPL-AC — `ww team show`

Status: done 2026-12-28 (b5c13e25)

Prints a team as data (DSGN-S).

Depends on: IMPL-AB

Blocks: IMPL-AI, IMPL-AL

Files: a new `src/ww/teams.py`, a new `src/ww/cli_ask.py`, its line in `src/ww/cli.py`, and tests.

Verify: PRD-AW is met, with a project of the catalog, a worktree of it, and a folder that is in no project.

## IMPL-AD — The list of models

Status: done 2026-12-28 (8c8a80f3)

Fetching, keeping and comparing the list, its age, and the newest model of a family (DSGN-X).

Depends on: IMPL-AB

Blocks: IMPL-AF, IMPL-AG, IMPL-AH

Files: a new `src/ww/model_list.py`, and tests with a prepared list.

Verify: PRD-AT and PRD-AU are met for the list itself: its age, a failed fetch and the next try, a broken answer, new and gone models also at a later call, a newer special form that is not the newest, and the settings file unchanged.

## IMPL-AE — Starting and ending the programs

Status: done 2026-12-28 (08ccdbf0, 27ed2f22, 1a4d3efc)

One place that starts a program with a text on standard input, ends it with everything it started, and can end all running ones at once; the function that finds a tool's program and refuses the places of PRD-AP; the short list of variables and the PATH that a tool gets; and the function that prepares the text and names the places (DSGN-Y). `_wait` of `src/ww/tasks.py` stays as it is, because it knows neither threads nor the error output. The stand-in service of the trial and the script `scripts/try_ask_tools.py` that starts it come into the repository here. The script finds an adapter by the name of its tool, so the three adapters need not change it.

Depends on: none

Blocks: IMPL-AF, IMPL-AG, IMPL-AH

Files: a new `src/ww/ask_run.py`, a new `src/ww/ask_places.py`, `src/ww/redact.py`, a new `scripts/try_ask_tools.py`, and tests that start real child processes.

Verify: after a time limit, after Ctrl-C, after TERM and after the terminal was closed no started process is left; a text with a key reaches the stand-in without it, and ordinary sentences arrive unchanged (PRD-AQ); a program in each of the places of PRD-AP is not started, from whichever folder the call comes, and no `git` is started to find that out; the tests of `redact` pass unchanged; the tests of `ww task run` pass unchanged.

## IMPL-AF — The adapter of Claude Code

Status: done 2026-12-28 (6bf1da8b, 27ed2f22)

`check` and `ask` as in DSGN-T and DSGN-U.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_claude.py`, a new `src/ww/ask_tool.py` with what the three adapters share, and tests.

Verify: PRD-AP and PRD-AR are met for this tool against stand-ins. By hand and without cost: the five lines under **Met when** in PRD-AO, each with the real program and the test service of `scripts/try_ask_tools.py`: no content of a file named in any of the ways; none of the tools that the service asks for is carried out; no word of an instruction file, a skill or a hook in the three places, and the hook does not run; one request; no new conversation in the history. Besides: a level cap and an address in the user's settings change nothing, and a test shows that the command line of the script and that of `ww ask` differ only in the address and its key.

## IMPL-AG — The adapter of OpenCode

Status: done 2026-12-28 (6bf1da8b)

`check` and `ask` as in DSGN-T and DSGN-V.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_opencode.py`, and tests.

Verify: PRD-AP and PRD-AR are met for this tool against stand-ins, and the same five lines of PRD-AO with the real program as in IMPL-AF, with the same comparison of the two command lines. The key of another provider does not reach OpenCode.

## IMPL-AH — The adapter of Codex

Status: done 2026-12-28 (6bf1da8b, 5dced151)

`check` and `ask` as in DSGN-T and DSGN-W, with the catalog that names no tools.

Depends on: IMPL-AD and IMPL-AE

Blocks: IMPL-AI

Files: a new `src/ww/ask_codex.py`, and tests.

The trials of DSGN-W were made with Codex 0.180.0. When another version is installed, the task begins by repeating them with the script.

Verify: PRD-AP and PRD-AR are met for this tool against stand-ins, and the same five lines of PRD-AO with the real program as in IMPL-AF, with the same comparison of the two command lines. What the service asks for is refused as an unsupported call and not by the sandbox. A setting that Codex does not know fails the check, and nothing is sent. An event `error` with an answer after it is no failure. A router in `config.toml` gets nothing. An `AGENTS.md` in Codex's folder is named by the check.

## IMPL-AI — `ww ask`

Status: done 2026-12-28 (acafadda, 1a4d3efc)

The command with its steps in DSGN-R: the check of all seats, the answers, `facts.json`, the exit codes, `llm.provider: off`, the two signs of Codex's sandbox, and the help text with the way to run a long call (DSGN-Y, DSGN-Z).

Depends on: IMPL-AC, IMPL-AF, IMPL-AG and IMPL-AH

Blocks: IMPL-AJ, IMPL-AK, IMPL-AP

Files: a new `src/ww/ask.py`, a new `src/ww/ask_check.py`, `src/ww/cli_ask.py`, and tests.

Verify: PRD-AL, PRD-AN, PRD-AP, PRD-AQ, PRD-AR and PRD-AV are met with stand-ins for the three programs, and PRD-AX and PRD-AU for what the check says.

## IMPL-AJ — `ww models`

Status: done 2026-12-28 (f93d6378)

The list as a table and as data, with what this machine can use (DSGN-X).

Depends on: IMPL-AI

Blocks: IMPL-AK

Files: a new `src/ww/ask_models.py`, `src/ww/cli_ask.py`, and tests.

Verify: PRD-AS is met, also with a tool that is missing, one without a login and one that does not answer; and with `llm.provider: off` neither Codex nor OpenCode is started.

## IMPL-AK — Trials with the real programs

Status: in progress: the trial from a session of Codex, with a person who allows the call (TST-CS, TST-CT)

With invented, harmless texts and through `ww ask` itself, as TST-CR, TST-CS and TST-CT say. These are all the paid calls. There are no more than eight; a session counts as one, though its short order makes several requests:

| Trial | Requests to a model | Sessions started for it |
|---|---|---|
| TST-CR: one call with a seat of each tool, asking for a file with an invented word, at the level `low` | 3 | None |
| TST-CS from a session of Claude Code, which is the one that carries out this task | 1 | None |
| TST-CS from a session of OpenCode | 1 | 1 |
| TST-CS from a session of Codex. A person has to allow the call | 1 | 1 |
| TST-CT, in the same sessions, with a stand-in program | None | None |

So OpenAI's key is used for one text and one short session. When a call fails for a reason that a repeat does not mend, it is reported and not tried again. The owner's settings are not changed. In the trial from Codex the owner answers Codex's question, for this one call and not for later ones. A tool without a login is not tried, and the report says so. The time limits of the command tools of Codex and OpenCode are looked up and entered in DSGN-Z.

Depends on: IMPL-AI and IMPL-AJ

Blocks: IMPL-AL

Files: the design part, with version, day, number of calls and what was seen, and wherever a fact was UNKNOWN. The full record goes under `docs/features/walter-worker-swarm/raw/research/`, which stays on the machine.

Verify: the parts of PRD-AL, PRD-AO and PRD-AV that ask for the real programs are met, or are reported as open with the reason, and the owner says whether that counts as done; QUES-T has its answer.

## IMPL-AL — Telling the user

Status: done 2026-12-28 (5add4e45)

The commands and settings in the README; there also that Codex asks at each call; a row and a picture in the list of features; the new keys in the settings document of core-cli; and memory-platform's sentence on `llm.provider: off`, which then has one more effect. The script `scripts/try_ask_tools.py` is named where the project says what is run before a release.

Depends on: IMPL-AC and IMPL-AK

Blocks: IMPL-AN

Files: `README.md`, `scripts/feature_pictures.py`, `pic/features/`, and the documents of [walter-worker](../../walter-worker/prd/walter-worker-prd-feature-list.md), [core-cli](../../core-cli/design/core-cli-design.md) and [memory-platform](../../memory-platform/design/memory-platform-design.md).

Verify: the test that compares the list of features with the README and the pictures passes; `run_spec_checks.py` has no new finding.

## IMPL-AN — The rule for Codex

Status: in progress: built in `a78dbca3`, repaired in `2f64e365` after the safety review. Its third part, the real session of TST-DD, needs the owner, who first says yes in `ww setup`

The allowed form also takes `--role`, `--team` and `--about` when IMPL-AP is built before this task (PRD-BD). Otherwise IMPL-AP adds them to it.

A pull request of its own, after the one of the other tasks. It builds the allowed form `--from-codex` with its limits, the conditions and the record; the step of `ww setup` and of `ww setup --remove` with its question and the proof by Codex's own checker; and what `ww purge`, `ww self-install --editable` and `ww check` do while the file is there (DSGN-AB). The README then says how `ww setup` brings the rule, what a session can send with it, and that `ww setup --remove` comes before the plugin is removed. The message of PRD-AV and the text for Codex then name the allowed form where the rule is in place.

This is a large task for what it saves: one question of Codex at each call, and `ww ask` in runs of Codex without a person. The owner's decision stands (ARD-AX), so it is built. The smallest alternative is to leave it out and let Codex ask; nothing else changes then, and the owner can choose that until the task begins.

Depends on: IMPL-AL

Blocks: none

Files: `src/ww/ask.py`, `src/ww/cli_ask.py`, a new `src/ww/codex_rule.py`, `src/ww/setup_steps.py`, `src/ww/purge.py`, `src/ww/ask_check.py`, `src/ww/ask_places.py`, `src/ww/ask_tool.py`, `src/ww/cli_self_install.py`, `src/ww/cli_check.py`, `README.md`, tests, and the [install-and-uninstall documents](../../install-and-uninstall/design/install-and-uninstall-design-setup.md) that list the steps of setup.

Verify: PRD-BC is met in its three parts. The second part repeats all rows of the table in DSGN-AB with the final rule, and tries what stands there as not tried, as far as that is possible without a person. The third part is one short order to a session of Codex and one text to a seat, both paid, and comes on top of the eight calls of IMPL-AK. The owner puts the rule in place with `ww setup` before it. The tests of `ww setup`, `ww purge` and `ww check` pass unchanged.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | IMPL-AB to IMPL-AL (cicidi/walter-worker#272) |
| 0.1.1 | 2026-12-28 | `ww team show`; the order of ARD-AT; no lasting rule for Codex |
| 0.2.0 | 2026-12-28 | After the review by Fable: the first real calls are done before the building, the script for the trials, all lines of PRD-AO in each adapter's task, two missing dependencies, and the number of paid calls |
| 0.3.0 | 2026-12-28 | The owner's answers (ARD-AX): IMPL-AN, the rule for Codex |
| 0.4.0 | 2026-12-28 | IMPL-AN is the last task, with a pull request of its own, and no other waits for it; it holds the allowed form with its limits. IMPL-AE: which program is started, and the PATH it gets |
| 0.5.0 | 2026-12-28 | IMPL-AK: eight calls at most, as in the test plan |
| 0.6.0 | 2026-12-28 | IMPL-AB to IMPL-AJ and IMPL-AL are done, IMPL-AK lacks the session of Codex; the files as they came to be |
| 0.7.0 | 2026-12-28 | After Fable's review of the code: IMPL-AB, IMPL-AC and IMPL-AE to IMPL-AI were repaired in `517df405`, `0de5802b` and `b980afc4`; their states stay |
| 0.7.1 | 2026-12-28 | IMPL-AI blocks IMPL-AP, the first task of the record; IMPL-AN: the labels of the record in the allowed form |
| 0.8.0 | 2026-12-28 | IMPL-AN is built, except the real session of its third part |
| 0.9.0 | 2026-12-28 | IMPL-AN: the repairs after the safety review; it now also changes the installer and adds `src/ww/start.py` |
