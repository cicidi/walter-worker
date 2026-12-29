---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — Test Plan: setup of the terminal

This is a part of the [test plan](install-and-uninstall-test-plan.md). Case identifiers continue from TST-AX.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-AY** | PRD-AN, PRD-AO, PRD-AP | tmux missing, too old, or in place; the right command for brew, apt, dnf and pacman; `sudo` only after a separate yes; with `--yes` or without a terminal the command is printed and not run; an install that brings an old version is reported | `tests/python/test_setup.py` | pass 2026-12-26 |
| **TST-AZ** | PRD-AS, PRD-AR | A plugin is fetched at its commit; another commit or a failed download leaves the old one in place; a second run fetches nothing | the same file | pass 2026-12-26 |
| **TST-BA** | PRD-AO, PRD-AP | With `--dry-run`, or when the answer is no, nothing changes; without `cargo` setup still succeeds | the same file | pass 2026-12-26 |
| **TST-BB** | PRD-AQ, PRD-AR | The block goes to the top of an existing file, into a new one, into the target of a link, and into `~/.config/tmux/tmux.conf` when only that is there; the user's text stays the same, byte for byte; a second run changes nothing; `ww restore setup` brings the old file back; the saves are for the user only; a running server keeps the user's own values; the file that `XDG_CONFIG_HOME` names is found, even by a program that does not know the variable; the server reads all of the user's files; a file that cannot be read is named | `tests/python/test_tmux_block.py` | pass 2026-12-27 |
| **TST-BC** | PRD-AP | The lines the shipped file replaces are found in the owner's file of 2026-12-26 (the fixture is a copy without a person's paths), including its `status-right` and `@continuum-restore on`, and they are taken out only after a yes; the user's own lines stay | the same file | pass 2026-12-26 |
| **TST-BD** | PRD-AT | `--remove` gives back the file as it was before setup, byte for byte, even when lines were taken out, puts the old status line back, unsets the hooks in the running server, and leaves the saves and the notes; after a restore no line is there twice; a status bar that setup could not switch on stays when the user switches it on | the same file, `tests/python/test_setup.py` | pass 2026-12-27 |
| **TST-BE** | PRD-AU | The check fails without a plugin, without the block and without the call in `status-right`; it is skipped where setup never ran | `tests/python/test_cli_check.py` | pass 2026-12-26 |
| **TST-BF** | PRD-AN, PRD-AT | A fresh session without tmux shows the line once a day; a changed shipped file is copied again; purge stops while the block is there | `tests/hooks/on-session-start.bats`, `tests/python/test_purge.py` | pass 2026-12-26 |
| **TST-BK** | PRD-AP, PRD-AT | A `status-right` that stops the saving is found, and one that saves is not; after a yes the user's line stays and the running server calls the save once, also when it reads the file twice; after a no nothing changes; `--remove` gives the file back byte for byte | `tests/python/test_tmux_block.py`, from `test_a_status_right_that_stops_the_saving_is_found` on | pass 2026-12-27 |
| **TST-BL** | PRD-BB, PRD-AP, PRD-AT | Without Codex nothing is said. The line is written after a yes only, not with `--yes` alone; the rest of the file reads as before and a copy is kept. A title of the user's own and a file that cannot be read are left alone. A second run changes nothing; `--remove` leaves the file as it was before, also one with CRLF, and leaves the user's own line. What came into the file while setup asked is kept | `tests/python/test_setup.py`, from `test_the_line_for_codex_is_written_after_a_yes_and_taken_out_again` on | pass 2026-12-28 |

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
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.0 | 2026-12-27 | TST-BK added: a `status-right` of the user's own |
| 0.5.0 | 2026-12-28 | TST-BL added: the setting of Codex (cicidi/walter-worker#275) |
| 0.5.1 | 2026-12-28 | TST-BL: CRLF, a change meanwhile, and what `--remove` leaves (cicidi/walter-worker#275) |
