---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — Test Plan: setup of the terminal

This is a part of the [test plan](install-and-uninstall-test-plan.md). Cases go on from TST-AX.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-AY** | PRD-AN, PRD-AO, PRD-AP | tmux missing, too old, or in place; the right command for brew, apt, dnf and pacman; `sudo` only after a yes of its own; with `--yes` or without a terminal it is printed and not run; an install that brings an old version is reported | `tests/python/test_setup.py` | pass 2026-12-26 |
| **TST-AZ** | PRD-AS, PRD-AR | A plugin is fetched at its commit; another commit or a failed download leaves the old one in place; a second run fetches nothing | the same file | pass 2026-12-26 |
| **TST-BA** | PRD-AO, PRD-AP | `--dry-run` and a no change nothing; without `cargo` setup still succeeds | the same file | pass 2026-12-26 |
| **TST-BB** | PRD-AQ, PRD-AR | The block goes to the top of an existing file, into a new one, into the target of a link, and into `~/.config/tmux/tmux.conf` when only that is there; the text of the user stays byte for byte; a second run changes nothing; `ww restore setup` brings the old file back; the saves are for the user only; a running server keeps the user's own values; the file `XDG_CONFIG_HOME` names is found, also by a program that does not know it; the server reads every file of the user's; a file that cannot be read is named | `tests/python/test_tmux_block.py` | pass 2026-12-27 |
| **TST-BC** | PRD-AP | The lines the shipped file replaces are found in the owner's file of 2026-12-26 (a copy without paths of a person is the fixture), its `status-right` and `@continuum-restore on` among them, and only on a yes are they taken out; lines of the user's own stay | the same file | pass 2026-12-26 |
| **TST-BD** | PRD-AT | `--remove` gives back the file as it was before setup, byte for byte, also when lines were taken out, puts the old status line back, unsets the hooks in the running server, and leaves the saves and the notes; after a restore no line is there twice; a status bar setup could not switch on stays when the user does | the same file, `tests/python/test_setup.py` | pass 2026-12-27 |
| **TST-BE** | PRD-AU | The check fails without a plugin, without the block and without the call in `status-right`; it is skipped where setup never ran | `tests/python/test_cli_check.py` | pass 2026-12-26 |
| **TST-BF** | PRD-AN, PRD-AT | A fresh session without tmux shows the line once a day; a changed shipped file is copied again; purge stops while the block is there | `tests/hooks/on-session-start.bats`, `tests/python/test_purge.py` | pass 2026-12-26 |

## Test Execution Order

In the order of the table.

## Expected Pass Threshold

Every case passes.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | After the spec review: cases for what is kept and put back |
| 0.3 | 2026-12-27 | TST-BB and TST-BD: more than one file, a restore before `--remove`, a file that cannot be read |
