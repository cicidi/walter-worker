---
feature: install-and-uninstall
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — Implementation Plan, part 04 (setup of the terminal)

This is a part of the [implementation plan](install-and-uninstall-impl-plan.md). It builds [DSGN-S to DSGN-U](../design/install-and-uninstall-design-setup.md), and IMPL-AG builds `ww status --versions` of DSGN-G.

## Global Constraints

- No test installs a system package, calls `sudo`, reaches the network or touches the real home folder: package managers, `git` and `cargo` are stand-ins in a temporary folder.
- A file that belongs to the user is backed up before it is changed.

## Acceptance Criteria

- TST-AY to TST-BF of the [test plan part](../test-plan/install-and-uninstall-test-plan-setup.md) and TST-BJ of the entry test plan pass.
- On the owner's machine, running `ww setup` twice changes something the first time and nothing the second time.

## Execution order

IMPL-AB comes first. IMPL-AC and IMPL-AD can be done side by side after it. IMPL-AE comes after these three. IMPL-AG depends on nothing.

## IMPL-AB — The frame of `ww setup`, tmux and the plugins

Status: done 2026-12-26 (8829da05)

`src/coworker/cli_setup.py` and `setup_steps.py`: the list of steps, the options, the question, the steps for tmux, the plugins, `claude-tmux` and the status bar (DSGN-S). The step for the configuration is called here and built in IMPL-AC.

Depends on: none

Blocks: IMPL-AC, IMPL-AD, IMPL-AE

Verify: TST-AY, TST-AZ, TST-BA and claude-status-bar TST-C pass.

## IMPL-AC — The block in `~/.tmux.conf`

Status: done 2026-12-26 (8829da05)

`src/coworker/tmux_block.py`: writing, updating and removing the block, and finding the lines the shipped file replaces (DSGN-T).

Depends on: IMPL-AB, tmux IMPL-A

Blocks: IMPL-AE

Verify: TST-BB, TST-BC and TST-BD pass.

## IMPL-AD — Check, session start, purge

Status: done 2026-12-26 (eb1e1af8)

The check `tmux` in `cli_check.py`, the line at session start, the renewal of the two files after an update, and the stop in `purge.py` (DSGN-U, DSGN-T).

Depends on: IMPL-AB

Blocks: IMPL-AE

Verify: TST-BE and TST-BF pass.

## IMPL-AE — README and CI

Status: done 2026-12-26 (PR #187; the CI job `test` of PR #205 ran them with `COWORKER_TMUX_TESTS=required`)

The README names `ww setup` as the second step of an install. CI installs tmux, so that the tests that need it run.

Depends on: IMPL-AB, IMPL-AC, IMPL-AD

Blocks: none

Verify: the CI job `test` runs the tmux tests and skips none of them.


## IMPL-AG — The versions of a machine

`ww status --versions` (DSGN-G, PRD-BA).

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/cli.py`, `src/coworker/installer.py`, `tests/python/test_cli.py`

Verify: TST-BJ passes.

Status: done 2026-12-26 (PR #207)

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | The CI job runs on Linux only (walter-worker ARD-N) |
| 0.3 | 2026-12-26 | IMPL-AE done; IMPL-AG added and done |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.2 | 2026-12-27 | The introduction, the Acceptance Criteria and the execution order name IMPL-AG |
