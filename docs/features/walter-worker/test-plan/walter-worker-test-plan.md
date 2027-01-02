---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# walter-worker — Test Plan

This parent test plan says how to run every area's tests and maps the parent requirements to the area test plans that verify them.

## Test Cases

| ID | Covers | Case | Where |
|---|---|---|---|
| **TST-A** | PRD-A | Install, update, and uninstall behave as specified | [install-and-uninstall test plan](../../install-and-uninstall/test-plan/install-and-uninstall-test-plan.md) |
| **TST-B** | PRD-B | Configuration commands and sync behave as specified | [core-cli test plan](../../core-cli/test-plan/core-cli-test-plan.md) |
| **TST-C** | PRD-C | Feature commands and activation behave as specified | [feature-system test plan](../../feature-system/test-plan/feature-system-test-plan.md) |
| **TST-D** | PRD-D | Session capture, import, and the dashboard behave as specified | [analytics-listener test plan](../../analytics-listener/test-plan/analytics-listener-test-plan.md), [analytics-dashboard test plan](../../ui/features/web-dashboard/test-plan/web-dashboard-test-plan.md) |
| **TST-E** | PRD-E | Memory capture, merge, curation, and snapshots behave as specified | [memory-platform test plan](../../memory-platform/test-plan/memory-platform-test-plan.md) |
| **TST-F** | PRD-F | The review loop and `find-issues` behave as specified | [autoworker test plan](../../autoworker/test-plan/autoworker-test-plan.md) |
| **TST-G** | PRD-G | No hook stops a session through its own failure | The hook cases in the analytics-listener and memory-platform test plans |
| **TST-H** | PRD-H | No session content leaves the machine except where documented | No automated test; checked by review of each design's privacy section |
| **TST-I** | PRD-I | The lead of a feature, its team and the list of sessions behave as specified | [walter-worker-swarm test plan](../../walter-worker-swarm/test-plan/walter-worker-swarm-test-plan.md) |

These cases belong to no area:

| ID | Covers | Case | Where | Result |
|---|---|---|---|---|
| **TST-V** | PRD-X | `ww` and `coworker` start the same program | by hand: `ww --help` and `coworker --help` | pass 2026-12-26 |
| **TST-Z** | PRD-X | After `ww migrate names` the status line, the service and the tmux file that ran `coworker` run `ww`, with a copy of the settings; the user's own stays; without `bin/ww` nothing changes. `--dry-run` prints the changes the real run makes and makes none, also for the folder. Started under the old name, the program tells a person so, but not a hook. A question to the memory counts under both names | `tests/python/test_new_name.py` | pass 2026-12-28 |
| **TST-X** | PRD-K, PRD-P | With keys in the environment a plain run sees none and leaves out the tests marked `real`; the seed script leaves the default database as it was | `tests/python/test_no_harm.py`: `test_only_a_test_marked_real_sees_a_key_and_only_when_asked_for`, `test_the_seed_script_refuses_the_database_in_use` | pass 2026-12-26 |
| **TST-Y** | PRD-J | After the whole suite an empty home folder is still empty; the hook names the skill whose text changed without a new version, reads the staged file, and lets a deleted skill pass | TST-N and TST-Q of the [part on developer tooling](walter-worker-test-plan-dev-tooling.md) | pass 2026-12-26 |
| **TST-AA** | PRD-X | The new folder and variable count before the old ones, in Python and in the shell, and both give the same folder; a `~/.ww` that is not ours does not count; a project's `.ww/` counts before its `.coworker/` in each folder on the way up; only the files on the guard's list name an old one | `tests/python/test_places.py` | pass 2026-12-27, Linux, with the short list |
| **TST-AB** | PRD-X | With only the old folder, only the new one, or the new one and its link, every area reads and writes the same data; the tmux file finds its scripts and plugins in all three | `tests/python/test_places.py` and the tests of each area | pass 2026-12-27 on Linux, on a clean clone of `cd6b4a0a` |
| **TST-AC** | PRD-X | The move keeps every file and leaves the link; a database that is open during the move goes on, in both journal modes; without the swap call a file written in between is kept, and it replaces none that came into the new folder meanwhile; a second run changes nothing, and it finishes a stopped one; after the move the installer, the purge, the status line and the uninstall for OpenCode still know what is ours; a folder `~/.ww` that is not ours, or a failed rename, leaves all as it was and says why; no plugin update moves it | `tests/python/test_new_name.py` | pass 2026-12-27 on Linux, on a clean clone of `f8ac2af0`; pass 2026-12-28 on a Mac of GitHub, the swap call included ([run](https://github.com/cicidi/walter-worker/actions/runs/52367611818)) |
| **TST-AD** | PRD-X | A new installation has `~/.ww`, with `~/.coworker` as a link to it; the purge removes both; the uninstall leaves both | `tests/python/test_new_name.py`, `tests/setup/` | pass 2026-12-27 on Linux, on a clean clone of `cd6b4a0a` |
| **TST-AE** | PRD-X | `python -m coworker.<module>` of an older hook runs the module of the package `ww`, and both names give the same module object; a new hook works with a build that has no `ww` | `tests/python/test_new_name.py` | pass 2026-12-27, Linux |
| **TST-AG** | PRD-AA | `CLAUDE.md` holds one line; Codex gets the private file first, a long one cut, and Claude Code does not; `ww init` prints the command | `test_hooks.py`, `test_repo_hygiene.py`, `test_init_command.py`; a real Codex by hand | pass 2026-12-28, Codex 0.154.0 |
| **TST-AH** | PRD-AB, PRD-AC | OpenCode gets the private file, the feature, the handoff and the open tasks in its first request, and the new ones after a feature was activated; a subagent and a session of unknown kind do not; with the program missing, a script that fails or hangs, or the support off, an edit goes on and nothing is added; an edit that the user stops while the script runs is not made, and the next one is | `test_hooks.py`, `opencode-rules.bats`; a real OpenCode by hand | pass 2026-12-28, OpenCode 1.19.5 |

TST-J to TST-U, about the repository's own checks, tests and scripts, are in the part [developer tooling](walter-worker-test-plan-dev-tooling.md).

TST-AI to TST-CN and TST-DA to TST-DM, about `AGENTS.md` and `AGENTS.local.md`, are in the part [the project's two files](walter-worker-test-plan-project-files.md).

## Test Execution Order

Run `bats tests/setup/` first, because the installer sets up the files the other areas use. Then `python3 -m pytest tests/`, which covers every Python area. The order inside pytest does not matter.

Use the [CLI compatibility standard](../../../compatibility.md) and [four-client checklist](../../install-and-uninstall/test-plan/install-and-uninstall-test-plan-compatibility.md) for Claude Code, Codex, OpenCode, and Cursor acceptance runs.

## Expected Pass Threshold

Every bats and pytest case must pass; the threshold is 100%. An area requirement without a test is listed in that area's test plan as not verified.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D |
| PRD-E | TST-E |
| PRD-F | TST-F |
| PRD-G | TST-G |
| PRD-H | TST-H |
| PRD-I | TST-I |
| PRD-J to PRD-P | TST-J to TST-U, in the [part](walter-worker-test-plan-dev-tooling.md#traceability); PRD-K and PRD-P also TST-X |
| PRD-X | TST-V, TST-Z, TST-AA to TST-AE |
| PRD-AA | TST-AG |
| PRD-AB, PRD-AC | TST-AH |
| PRD-AD | [Claude Code and Codex release checklist](walter-worker-test-plan-client-parity.md) |
| PRD-AE to PRD-AS | TST-AI to TST-CN and TST-DA to TST-DM, in the [part](walter-worker-test-plan-project-files.md#traceability) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-24 | Written as the parent entry linking every sub-feature test plan; the legacy test plan linked as a part |
| 0.2 | 2026-12-25 | TST-A names install-and-uninstall; TST-I added for walter-worker-swarm (ARD-C) |
| 0.3 | 2026-12-25 | Part added: developer tooling, TST-J to TST-U; the known failure removed, because commit `f6f760f` made the test accept that folder |
| 0.4 | 2026-12-26 | The older test plan is deleted (ARD-L) |
| 0.5 | 2026-12-26 | The areas are features at the top level (ARD-M) |
| 0.6 | 2026-12-26 | Traceability of PRD-X; TST-V added |
| 0.7 | 2026-12-26 | TST-X added |
| 0.8 | 2026-12-26 | New cases for the faults of the review of 2026-12-25 |
| 0.9 | 2026-12-26 | TST-X passes; it covers PRD-K and PRD-P, not PRD-J |
| 0.10 | 2026-12-26 | TST-Y passes |
| 0.11 | 2026-12-26 | TST-Z added |
| 0.12 | 2026-12-26 | TST-AA to TST-AE added |
| 0.13 | 2026-12-26 | TST-AA to TST-AE after the review of DSGN-L (ARD-Q) |
| 0.13.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.14.0 | 2026-12-28 | TST-AG added |
| 0.15.0 | 2026-12-28 | TST-Z: `--dry-run`; TST-AC: ran on a Mac |
| 0.16.0 | 2026-12-28 | TST-AH added |
| 0.16.1 | 2026-12-28 | TST-AH passes |
| 0.16.2 | 2026-12-28 | TST-AH: a feature activated later, a session of unknown kind; run again, passes |
| 0.16.3 | 2026-12-28 | TST-AH: a call that the user stops; passes |
| 0.16.4 | 2026-12-28 | Traceability of PRD-AD |
| 0.16.5 | 2026-12-28 | TST-AC: a file that comes into `~/.ww` during the move is not replaced |
| 0.17.0 | 2026-12-28 | Part added: the project's two files, TST-AI to TST-CJ, none run |
| 0.17.1 | 2026-12-28 | The part on the project's two files goes to TST-CK |
| 0.17.2 | 2026-12-28 | The part on the project's two files goes to TST-CN |
| 0.17.3 | 2026-12-28 | The part on the project's two files goes to TST-DF |
| 0.17.4 | 2027-01-01 | The part on the project's two files goes to TST-DG |
| 0.17.5 | 2027-01-01 | The part on the project's two files goes to TST-DJ |
| 0.17.6 | 2027-01-02 | The part on the project's two files goes to TST-DM |
