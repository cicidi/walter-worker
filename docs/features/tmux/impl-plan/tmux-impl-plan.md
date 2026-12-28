---
feature: tmux
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# tmux — Implementation Plan

Builds the [design](../design/tmux-design.md). The tasks that put it onto a machine are [install-and-uninstall IMPL-AB to IMPL-AE](../../install-and-uninstall/impl-plan/install-and-uninstall-impl-plan-04-setup.md).

## Global Constraints

- No test and no command of this plan touches the tmux server of the person who runs it: tests set `TMUX_TMPDIR` and `HOME` to folders of their own, unset `TMUX`, and use the server name `default` there; `-L` only for the cases with a server of another name.
- Shell code runs with the `bash` 3.2 of macOS and uses no option that only GNU tools have.
- New code goes under `src/ww/` with tests under `tests/`, and passes `ruff`, `shellcheck` and `pytest`.

## Acceptance Criteria

- Every case of the [test plan](../test-plan/tmux-test-plan.md) passes.
- The owner's machine runs on the shipped configuration and looks as before.

## Execution order

IMPL-A and IMPL-B share no file and can be done side by side. IMPL-C needs the names of IMPL-A. IMPL-D needs all of them, and setup.

## IMPL-A — The shipped configuration and the restore script

Status: done 2026-12-26 (commits `b26e11bb` to `6b1c9a97`)

`src/coworker/tmux/tmux.conf` and `restore_on_start.sh`, and both in the package data of `pyproject.toml` (DSGN-A, DSGN-B, DSGN-D, DSGN-E).

Depends on: none

Blocks: IMPL-C, IMPL-D, IMPL-E

Verify: TST-A to TST-E pass.

## IMPL-B — `ww tmux open`

Status: done 2026-12-26 (commit `cd5a4a13`)

`src/coworker/cli_tmux.py` with the command `open`, and the rule for the name in one function (DSGN-C).

Depends on: none

Blocks: IMPL-C

Verify: TST-F passes.

## IMPL-C — Noting and resuming Claude Code sessions

Status: done 2026-12-26 (commit `cd5a4a13`)

`ww tmux note` and `ww tmux resume` in `src/coworker/tmux_sessions.py`, and the two hooks of tmux-resurrect in the shipped configuration (DSGN-F, DSGN-G).

Depends on: IMPL-A, IMPL-B

Blocks: IMPL-D

Verify: TST-G and TST-H pass.

## IMPL-D — The owner's machine changes over

Status: done 2026-12-27 (842e0ec7, the version that was installed)

Run `ww setup` there: after a backup, the block goes into `~/.tmux.conf` and the lines that the shipped file replaces come out. The running server reads the user's whole file and no session is closed.

Depends on: IMPL-A, IMPL-C, and install-and-uninstall IMPL-AC

Blocks: none

Verify: TST-J passes. TST-K waits for the next restart of the machine.

## IMPL-E — The waiting sessions in the bar

Status: done 2026-12-27 ([PR 235](https://github.com/cicidi/walter-worker/pull/235))

Put the key and the count of `ww lead inbox` into the shipped configuration, and let `ww setup --remove` unbind the key (DSGN-B, ARD-G).

Depends on: IMPL-A

Blocks: none

Verify: TST-B passes.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | How the tests get a server of their own |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-27 | IMPL-E added and done |
| 0.3.1 | 2026-12-27 | IMPL-D done; IMPL-E: its pull request |
| 0.4.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
