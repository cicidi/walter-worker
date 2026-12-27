---
feature: feature-system
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Feature System — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `a0f4ce0`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/feature-system-design.md).

## Global Constraints

Every file access goes through the name check in DSGN-A. Activation writes only the given project's `CLAUDE.local.md` and never text outside the feature markers; the code does not fully meet the second part today, because blank lines accumulate (QUES-G in the design). Records keep unknown keys across a load and save.

## Acceptance Criteria

The feature is done when the tasks below are done, the pytest suites listed in each Verify line pass, and the open questions in the design are each fixed or explicitly accepted by the owner. None is blocking.

## Execution order

IMPL-A first, because every command reads and writes records through it. IMPL-B depends on IMPL-A. IMPL-C and IMPL-D depend on IMPL-A and IMPL-B and can proceed in parallel. IMPL-E depends on all of them. IMPL-F depends on IMPL-A to IMPL-C. IMPL-G and IMPL-H each depend on IMPL-F, and IMPL-I depends on IMPL-H. IMPL-J depends on IMPL-G.

## IMPL-A — Records and names

Store records as YAML under `~/.coworker/features/`, enforce the name rule on every access, and keep unknown keys (DSGN-A, DSGN-B). Depends on nothing. Blocks IMPL-B, IMPL-C, IMPL-D, IMPL-E, and IMPL-F.

Verify: `tests/python/test_features_manager.py::test_create_invalid_name` and `tests/python/test_config.py` `test_load_save_preserves_unknown_keys` pass.

## IMPL-B — Block injection

Build the delimited block, remove every existing feature block, and place the new one at the placeholder or the end of `CLAUDE.local.md` (DSGN-D). Depends on IMPL-A. Blocks IMPL-C, IMPL-D, IMPL-E, IMPL-F, and IMPL-O.

Verify: `tests/python/test_local_claude_md.py` `test_inject_feature_replaces_previous` and `test_remove_feature_only_removes_specified` pass.

## IMPL-C — Commands

The nine subcommands with their options and exit statuses (DSGN-C). Depends on IMPL-A and IMPL-B. Blocks IMPL-E and IMPL-F.

Verify: `tests/python/test_features_manager.py` `test_create_duplicate` and `test_activate_deactivates_previous_first` pass, and the `TestFeature*` classes in `tests/python/test_cli.py` pass. Those classes include the two removal classes named under IMPL-D.

## IMPL-D — Removal across projects

Deactivate in the current project, delete the record, and clear the block from other catalog projects after backing each file up (DSGN-E). Depends on IMPL-A and IMPL-B. Blocks IMPL-E.

Verify: `tests/python/test_features_manager.py::test_remove_deactivates_if_active` passes, and `tests/python/test_cli.py` `TestFeatureRemoveSweepsOtherProjects` and `TestFeatureRemoveReportsKeptDocs` pass. The backup taken before the sweep has no test yet (TST-K in the test plan).

## IMPL-E — Old "initiative" name

Read the old folder in place, recognize old markers and the old placeholder, and keep the hidden `initiative` command group (DSGN-F). `ww upgrade` migrates old markers in the known files (`src/coworker/marker_migration.py`). All of it is removed after 0.2.0 (ARD-F). Depends on IMPL-A to IMPL-D. Blocks nothing.

Verify: `tests/python/test_local_claude_md.py` `test_legacy_placeholder_is_read_and_upgraded`, `tests/python/test_cli.py` `test_alias_mirrors_every_feature_subcommand`, and `tests/python/test_marker_migration.py` pass.

## IMPL-F — The feature gate and the handoff

Status: done 2026-12-14 (branch feat/feature-context-handoff)

The gate, the handoff commands, the hooks that call them, and the filter for keys (DSGN-G, DSGN-H).

Depends on: IMPL-A, IMPL-B, IMPL-C.

Blocks: IMPL-G, IMPL-H.

Verify: `tests/python/test_feature_gate.py`, `tests/python/test_handoff.py`, `tests/python/test_feature_worktree.py` and `bats tests/hooks/` pass.

## IMPL-G — The fixed facts

Status: done 2026-12-14 (branch feat/session-start-facts)

`facts.py`, the two record fields, the hook and the name for notes (DSGN-I).

Depends on: IMPL-F.

Blocks: IMPL-J.

Verify: `tests/python/test_facts.py` and `bats tests/hooks/on-session-start.bats` pass.

## IMPL-H — Readers of the own marker

Status: done 2026-12-25 (walter-worker PR #145)

Every reader of the feature block also knows `WW-FEATURE`, and its block takes precedence over a `FEATURE` block in the same file (DSGN-F, ARD-I).

Depends on: IMPL-F.

Blocks: IMPL-I.

Verify: TST-S passes.

## IMPL-I — Writers of the own marker

Status: done 2026-12-25 (commits `772b102`, `05b378d`); taken back by IMPL-N

`ww feature activate` writes `WW-FEATURE`. An older block that is walter-worker's is replaced at the next activation in that checkout; until then it is read as before (DSGN-F, ARD-J).

Depends on: IMPL-H.

Blocks: IMPL-N.

Verify: TST-T passes.

## IMPL-J — The context of each project in scope

Status: done 2026-12-25 (commits `0033511`, `c4e6f85`)

One `Context of` line per project in the fixed facts, and the step of the feature skill that reads them (DSGN-I). The catalog fields it reads are built by IMPL-J of the core CLI. `feature start` adds a folder under its catalog name, so that its line is found.

Depends on: IMPL-G.

Blocks: none.

Verify: TST-V passes.

## IMPL-K Switches of the edit gate

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `9814763`；后续修正提交 `aa83cd1`）

`src/coworker/analytics/hooks/feature_gate.py` reads `hooks.feature_gate`, `hooks.feature_gate_skip` and `hooks.sdd_scope` from the settings file. A catalog project's own file is consulted before the user's, so a project can switch the gate off for itself, or keep it on a machine that has it off. A file outside the catalog is not consulted. The folders of the skip list need no feature whenever the gate is on, even when a settings file says `hooks.feature_gate: true`; until commit `aa83cd1` such a line made the gate ignore the list (core-cli DSGN-K, install-and-uninstall DSGN-L).

**依赖：** 无（本计划内）；它读取的设置模块由 core-cli 的实施计划第 02 部分完成
**挡住：** 无
**完成标准：** TST-W passes.

## IMPL-L Skill order rules

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `1f98d60`）

`src/coworker/analytics/hooks/skill_gate.py` reads the skill-order file, the file that `skills.rules_file` names. For a skill, the file lists the skills that must have run earlier in the same session. The gate refuses the call until they have, and the refusal names the missing skills. A skill has run when it was called and not refused, or when the user typed it. Only a call that the model makes is checked; a skill the user types always runs. With no skill-order file, or one that cannot be read, nothing is refused (core-cli DSGN-K).

**依赖：** 无（本计划内）；它读取的设置模块由 core-cli 的实施计划第 02 部分完成
**挡住：** 无
**完成标准：** TST-Y passes.

## IMPL-M Skills kept on in every session

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `be93d4c` 和 `cc289af`）

`src/coworker/analytics/hooks/on-session-start.sh` reads `skills.auto_apply` and tells the model, at every session start, to load each skill of the list. In a catalog project that has a list of its own, that list is used in place of the user's; the two are not joined. Outside the catalog the user's list is the only thing the model is told. The hook also reads `memory.feature_notes` from the settings file, a catalog project's own file first (core-cli DSGN-K, install-and-uninstall DSGN-L).

**依赖：** 无（本计划内）；它读取的设置模块由 core-cli 的实施计划第 02 部分完成
**挡住：** 无
**完成标准：** TST-X passes.

## IMPL-N `FEATURE` written again

Status: done 2026-12-25 (commit `b434f87`)

`ww feature activate` and the migration in `ww upgrade` write `FEATURE`. Activation, deactivation and `ww purge` no longer ask who owns a `FEATURE` block. The readers stay as they are (DSGN-F, ARD-K).

Depends on: IMPL-I.

Blocks: none.

Verify: TST-S and TST-T pass.

IMPL-O and IMPL-P are in [part 02, the standing rules](feature-system-impl-plan-02-standing-rules.md). IMPL-Q, IMPL-R and IMPL-T are in [part 03, the PR mode](feature-system-impl-plan-03-pr-mode.md).

## IMPL-S — Writing the rules loses nothing

PRD-AX: comments and other keys, a missing end marker, a backslash.

Depends on: nothing. Blocks: IMPL-U.

Files: `src/coworker/rules.py`, `src/coworker/adapters/claude.py`

Verify: TST-BE passes.

Status: done 2026-12-26 (PR #192)

## IMPL-U — A wrong rules file stops nothing halfway

QUES-O to QUES-R: the rules are read and checked before anything is changed; a switch makes one backup of all files it changes and writes through a temporary file; the Rules page says where a switch goes and when an edit made by hand takes effect.

Depends on: IMPL-S. Blocks: nothing.

Files: `src/coworker/rules.py`, `src/coworker/adapters/claude.py`, `src/coworker/features/manager.py`, `src/coworker/cli.py`, the page Rules in the browser and in the terminal

Verify: TST-BG passes.

Status: done 2026-12-26 (PR #204)

## IMPL-V — Removing a feature reaches its worktree

The answer to QUES-AA (DSGN-E).

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/cli.py`, `src/coworker/features/worktree.py`

Verify: TST-BJ passes.

Status: done 2026-12-26 (PR #201)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft as `initiative-system` (never committed) |
| 0.2 | 2026-11-24 | Rewritten as a record of shipped work with Verify lines; added Acceptance Criteria (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: IMPL-D Verify names the existing sweep and kept-docs tests; IMPL-C and IMPL-D Verify lines made consistent; the blank-line gap noted in Global Constraints (ARD-D, ARD-E) |
| 0.4 | 2026-12-07 | IMPL-E: marker migration and removal point (ARD-F) |
| 0.5 | 2026-12-14 | IMPL-F: the feature gate and the handoff (ARD-G) |
| 0.6 | 2026-12-14 | IMPL-G: the fixed facts (ARD-H) |
| 0.7 | 2026-12-25 | IMPL-H (done) and IMPL-I (todo): the marker of its own (ARD-I) |
| 0.8 | 2026-12-25 | IMPL-J (done): the context of each project in scope (PRD-Q) |
| 0.9 | 2026-12-25 | IMPL-I done (ARD-J) |
| 0.10 | 2026-12-25 | IMPL-K to IMPL-M moved here from install-and-uninstall (IMPL-S to IMPL-U) |
| 0.11 | 2026-12-25 | IMPL-N: `FEATURE` written again (ARD-K) |
| 0.12 | 2026-12-25 | IMPL-O and IMPL-P (done): the standing rules, in part 02; the blocking questions named anew |
| 0.13 | 2026-12-26 | IMPL-Q and IMPL-R (done): the PR mode, in part 03 |
| 0.14 | 2026-12-26 | IMPL-S added |
| 0.15 | 2026-12-26 | IMPL-U added |
| 0.16 | 2026-12-26 | QUES-M and QUES-N are closed |
| 0.17 | 2026-12-26 | IMPL-S is done |
| 0.18 | 2026-12-26 | IMPL-V added and done |
| 0.19 | 2026-12-26 | IMPL-U is done |
| 0.19.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.19.2 | 2026-12-27 | Execution order: IMPL-I is built; IMPL-T is named among the tasks of part 03 |
