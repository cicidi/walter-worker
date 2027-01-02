---
feature: claude-status-bar
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Test Plan

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A, PRD-B, PRD-C, PRD-D, PRD-E, PRD-G | The bar shows the session and keeps the figures; a prompt is counted once; a routed model is priced at its own rate, each reply once, and measured by its own window; no item is split in a narrow terminal; bad input never fails; no control character is printed, and the index of git stays as it was; `on` and `off` change only that setting, after a backup, and a bar of the user's own is kept. It was core-cli TST-V | `tests/python/test_draw_status.py`, `tests/python/test_status_line.py` | pass 2026-12-25 |
| **TST-B** | PRD-A | On the same input the owner's script and the program print the same items with the same values | By hand: both in a temporary home folder with one prepared document, colors taken out | pass 2026-12-26 |
| **TST-C** | PRD-F, PRD-E | Setup switches the bar on when no status line is set, changes nothing when it is this one, and with `--yes` keeps another one and says so; when it asks and the answer is yes, it replaces that one after a backup | `tests/python/test_setup.py` | pass 2026-12-26 |
| **TST-D** | PRD-F | On the owner's machine the setting names walter-worker's bar, and the bar is drawn under a real prompt | By hand | pass 2026-12-26: the setting runs `~/.coworker/bin/ww statusline draw`, and the bar with the build 608ea00 stood under the prompt of 12 running sessions |
| **TST-E** | PRD-H | The bar says `true` for a session with the name of a lead, with a teammate or with the mark, and `false` for any other, also without a database and for a teammate. The mark is left when Claude or the user calls a skill for leads, and by no other skill, prompt or subagent. The Live page marks such a session as a lead, and never a teammate | `test_it_says_whether_the_session_is_a_lead`, `test_a_session_that_used_a_skill_of_a_lead_is_one_before_it_has_a_teammate`, `on-pre-tool.bats`, `on-user-prompt.bats` | pass 2026-12-28 |
| **TST-F** | PRD-I | With a local remote: the same commit, one ahead, one behind, both, a branch that follows nothing, no remote; then one pushed without `-u`, one that follows master, a deleted one, one from a stranger's pull request, a remote with a slash in its name, a detached HEAD, a worktree and several remotes. No call of git is a fetch | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-G** | PRD-M | One staged, one changed and one new file are `3 files`, and an ignored one is not counted; with none it says `clean`; new files alone have no lines | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-H** | PRD-N | With a fixed clock, commits made 12 minutes, 3 hours and 2 days before are `12m`, `3h` and `2d` | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-I** | PRD-J | A stand-in `gh` answers an open pull request with passed, failed and running checks and with none, a draft, a merged one, one of a stranger's branch of the same name, and none; the bar shows each. After a push the checks are outdated, and a merged one says that there are newer commits; the newest run of a check counts; a full answer is not `no PR`. The question goes to the repository `gh` would take, also from a fork | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-J** | PRD-K, PRD-L | A `gh` that sleeps does not hold the bar up; many drawings within a minute start one question; a `gh` that hangs is stopped with all it started; so it is when the process that asks is killed; a failed write leaves nothing, and old files are removed; an answer eleven minutes old, or followed by a failure, is gray with its age; the file is the user's alone and holds no password; no control character is printed | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-K** | PRD-P | With the setting off `gh` is never started and the item is not there; the same when the setting cannot be read; the Flags page has the switch | `tests/python/test_branch_state.py`, `tests/python/test_switches.py` | pass 2026-12-28 |
| **TST-L** | PRD-O | With a git that never answers, the bar is drawn within the limit and the items show `-`; while the bar is drawn in a loop, commits in the same repository do not fail | `tests/python/test_branch_state.py` | pass 2026-12-28 |
| **TST-M** | PRD-I, PRD-J, PRD-B | In a real session of Claude Code, on a branch with an open pull request, the items are read by eye in a wide and in a narrow terminal | By hand | not run |
| **TST-N** | PRD-Q | Compare field order, presence, labels, icons, units, values, bold weight and colors for identical fixtures in Claude output and the Codex UI tree. Cover lead, tmux, nested folders, clean and dirty repositories, missing Git, stale checks, cost and context color transitions. | Automated comparison required in CI. Add a regression case for each omission. | not run |
| **TST-O** | PRD-Q | Restart both real clients with the same WW revision. Capture the default footer at 80, 120, 153 and 200 columns in color and with NO_COLOR. Include a long multilingual session name. Check every visible field, wrapping and clipping. Open the full view for overflow. | Terminal captures with versions and dimensions | not run |
| **TST-P** | PRD-Q | Start, resume and switch threads. Check identity, time, prompts, API calls, edits and cost against events. Include duplicate responses, mixed models, cache hits, long requests, host USD, zero, missing rates and unknown usage. | Fixture replay and live session comparison | not run |

## Test Execution Order

TST-A, TST-C, TST-E to TST-L, then TST-B, TST-D and TST-M by hand. For Codex run TST-N, TST-O and TST-P.

## Expected Pass Threshold

Every case passes. For PRD-Q attach one record per field and scenario to the PR. Include source, expected and observed value and style, default visibility, fallback, evidence and verdict. Use verified match, demonstrated host limitation, missing implementation or unverified. Only verified matches count toward full parity. A successful provider startup or a passing text-only test cannot establish a visual match. Block a parity claim while any difference remains.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-B |
| PRD-B | TST-A |
| PRD-C | TST-A |
| PRD-D | TST-A |
| PRD-E | TST-A, TST-C |
| PRD-F | TST-C, TST-D |
| PRD-G | TST-A |
| PRD-H | TST-E |
| PRD-I | TST-F, TST-M |
| PRD-J | TST-I, TST-M |
| PRD-K | TST-J |
| PRD-L | TST-J |
| PRD-M | TST-G |
| PRD-N | TST-H |
| PRD-O | TST-L |
| PRD-P | TST-K |
| PRD-Q | TST-N, TST-O, TST-P |


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | TST-D passes |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.2 | 2026-12-27 | TST-A: replies counted once, control characters, the index of git |
| 0.3.0 | 2026-12-28 | TST-E added |
| 0.4.0 | 2026-12-28 | TST-F to TST-M added |
| 0.4.1 | 2026-12-28 | TST-F to TST-L pass; TST-M is still to be done by hand |
| 0.5.0 | 2026-12-28 | TST-F, TST-I, TST-J and TST-K: the cases of a review |
| 0.6.0 | 2027-01-01 | TST-N through TST-P specify Codex verification. |
