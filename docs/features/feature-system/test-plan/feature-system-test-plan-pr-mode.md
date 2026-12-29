---
feature: feature-system
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — Test Plan: the PR mode

This is a part of the [test plan](feature-system-test-plan.md). It tests the [PRD part on the PR mode](../prd/feature-system-prd-pr-mode.md). Identifiers continue from the part [the standing rules](feature-system-test-plan-standing-rules.md), which ends at TST-AN.

Unless another file is named, the tests are in `tests/python/test_pr_mode.py`. They ran on 2026-12-26 on Linux against commit `f723df5a`; TST-BF ran against the change of IMPL-T. They use a temporary home folder and never call GitHub.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| TST-AO | PRD-AC, PRD-AI | Each form of opening or merging a pull request listed in the test asks | `test_opening_or_merging_a_pull_request_asks` | pass 2026-12-26 |
| TST-AP | PRD-AI | Commands that open or merge nothing, or only mention such a call, go on | `test_other_commands_go_on`, `test_a_link_in_the_message_is_not_the_repo_of_the_call` | pass 2026-12-26 |
| TST-AQ | PRD-AI | A shell script that holds such a call asks, even when the same command wrote it; one without it goes on | `test_a_shell_script_is_read_before_it_runs` | pass 2026-12-26 |
| TST-AR | PRD-AI | The GitHub tools of an MCP server that create or merge ask; those that read or review go on | `test_the_github_tools_ask` | pass 2026-12-26 |
| TST-AS | PRD-AD, PRD-AF | The session wins over the repository and the repository over the default; `reset` drops a setting; the bare command switches to the other mode; a wrong word changes nothing | `test_the_session_wins_over_the_repo_and_the_repo_over_the_default`, `test_with_no_word_it_switches_to_the_other_mode`, `test_repo_needs_a_checkout_and_a_wrong_word_changes_nothing` | pass 2026-12-26 |
| TST-AT | PRD-AD, PRD-AE | A repository's setting holds in its worktrees and nowhere else; a call is judged by the repository it runs in; one outside the catalog is left alone until it is set | `test_a_repo_setting_holds_in_all_its_worktrees_and_nowhere_else`, `test_the_command_is_judged_by_the_repo_it_runs_in`, `test_a_repo_outside_the_catalog_is_left_alone_until_it_is_set` | pass 2026-12-26 |
| TST-AU | PRD-AC | A call that names or would change the mode is not stopped, in either mode (ARD-W) | `test_a_call_that_names_or_changes_the_mode_is_not_stopped` | pass 2026-12-27 |
| TST-AV | PRD-AC, PRD-AF | A prompt that only mentions the command is left alone. Through the real hooks: the command starts no turn, another prompt is recorded, and one reply is printed for a call | `test_other_prompts_are_not_touched`; `tests/hooks/on-user-prompt.bats` "/pr-mode is carried out and starts no turn", "a prompt that only mentions it is recorded as any other"; `tests/hooks/on-pre-tool.bats` "in ask, opening a pull request asks, and one reply is printed for a call" | pass 2026-12-26 |
| TST-AW | PRD-AH, PRD-AJ | The status line shows the mode and what set it, for the default and a session; a broken repository settings file asks until the repository is set again | `tests/python/test_draw_status.py` `test_it_shows_the_pr_mode_and_what_set_it`; `test_a_broken_file_asks_until_it_is_set_again` | pass 2026-12-26 |
| TST-AX | PRD-AC, PRD-AF, PRD-AH | In a live Claude Code session the question appears in the default, auto and bypassPermissions modes, both shortcuts switch the mode, and the status line follows | by hand: put a harmless program named `gh` first in the `PATH`, start Claude Code in `tmux`, let it run `gh pr create` in each permission mode, then press the shortcuts and watch the status line | pass 2026-12-26 |
| **TST-BF** | PRD-AC, PRD-AE, PRD-AH, PRD-AI, PRD-AJ | Each form named in QUES-T and QUES-X asks, and harmless commands beside them go on; a gate that fails asks; switches at the same moment are all kept; a file that is not text stops nothing; the edit gate's note is shown with the question; `ww statusline on` writes `refreshInterval` | `test_the_forms_that_went_through_unseen_ask`, `test_harmless_commands_beside_those_forms_go_on`, `test_the_text_of_a_quoted_variable_is_no_option`, `test_a_script_that_calls_itself_ends`, `test_a_call_is_judged_by_the_folder_it_runs_in`, `test_only_the_origin_is_the_repositorys_own`, `test_the_repo_named_in_gh_repo_counts`, `test_repos_set_at_the_same_moment_are_all_kept`, `test_a_session_file_that_is_no_text_asks`, `test_the_note_of_the_edit_gate_is_kept_with_the_question`; `tests/hooks/on-pre-tool.bats` "each form of the call reaches the gate, and commands beside them print nothing", "a gate that cannot start or read its input asks; for other commands nothing is said", "the note of the edit gate is shown together with the question"; `tests/python/test_draw_status.py` `test_on_has_the_line_drawn_again_every_five_seconds` | pass 2026-12-26 |
| **TST-BK** | PRD-AC, PRD-AE, PRD-AI | `$'…'` with a quote in it, `<<` in arithmetic, a variable in the path of `gh api`, `gh pr revert`, the merge queue, `tmux` and `noglob` hide no call. Another repository is seen behind `-r` and `-m` of `gh pr merge`. Harmless commands beside them go on | `test_more_forms_that_went_through_unseen_ask`, `test_harmless_commands_beside_these_go_on`, `test_another_repo_is_seen_behind_the_options_of_each_command` | pass 2026-12-26 |
| **TST-BL** | PRD-AE, PRD-AJ | With nothing set, the mode is `auto` in a project of the catalog and a pull request goes on, also outside any repository; while a settings file cannot be read, it asks | `test_the_session_wins_over_the_repo_and_the_repo_over_the_default`, `test_outside_any_repo_the_default_holds`, `test_a_session_file_that_is_no_text_asks`, `test_a_broken_file_asks_until_it_is_set_again`; `tests/hooks/on-pre-tool.bats` "with no mode set, opening a pull request goes on" | pass 2026-12-27 |
| **TST-BM** | PRD-AC, PRD-AE | In `auto`, by default or set, a call for another repository, for one that cannot be told, or from outside any goes on. One that names a repository set to `ask` asks, unless the session is set to `auto` | `test_in_auto_nothing_asks`, `test_a_repo_set_to_ask_asks_from_everywhere_but_a_session_in_auto` | pass 2026-12-27 |
| **TST-BN** | PRD-K, PRD-AC, PRD-AF | In Codex a patch that adds, changes, deletes or moves a file in a checkout without a feature is refused, as a tool and as a shell command, also after `cd`; with a feature it goes on. A pull request in `ask` is refused, also when the gate cannot start, and goes on after the message `pr-mode auto`, which does nothing in Claude Code | `test_an_edit_in_codex_is_checked`, `test_what_codex_may_change_without_a_feature`, `test_codex_gets_a_refusal_because_it_cannot_ask`, `on-pre-tool.bats`; by hand in Codex 0.154.0 with a stand-in for the model | pass 2026-12-27 |
| **TST-BO** | PRD-K, PRD-AC, PRD-AF | In OpenCode an edit, a patch and a commit in a checkout without a feature are refused, also by a subagent, in another `workdir`, or for a file outside the session's checkout; with a feature they go on. A pull request in `ask` is refused, also inside a longer command, and goes on after the command `/pr-mode auto`. The same words switch nothing when they come as a message, from the tool `task`, from another command file, or into a session that is a subagent's or unknown | `test_opencode_gets_a_refusal_because_it_cannot_ask`, `test_a_patch_without_a_plain_space_before_the_name`, `on-pre-tool.bats`, `opencode-rules.bats`; by hand in OpenCode 1.19.5 with a stand-in for the model | pass 2026-12-28, OpenCode 1.19.5 |

The cases that judge a call run in a project set to `ask`; in `auto` a call that was missed would look like one that may go on.

No test covers:

- the calls of other programs, which stay unfound (ARD-T), and `find <folder> -delete`;
- the GraphQL requests that create a pull request or switch on automatic merging, and the MCP tool that switches it on;
- an error while a call is judged;
- the reply to `--repo` in a session with a setting of its own.

## Test Execution Order

TST-AS and TST-AT first, because the gate asks them for the mode. Then TST-AO to TST-AR and TST-AU, then the hooks (TST-AV) and the status line (TST-AW). TST-AX comes last, on the installed plugin.

## Expected Pass Threshold

Every case must pass.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-AC | TST-AO, TST-AU, TST-AV, TST-AX, TST-BF, TST-BK, TST-BM, TST-BN, TST-BO |
| PRD-AD | TST-AS, TST-AT |
| PRD-AE | TST-AT, TST-BF, TST-BK, TST-BL, TST-BM |
| PRD-AF | TST-AS, TST-AV, TST-AX, TST-BN, TST-BO |
| PRD-AH | TST-AW, TST-AX, TST-BF |
| PRD-AI | TST-AO, TST-AP, TST-AQ, TST-AR, TST-BF, TST-BK |
| PRD-AJ | TST-AW, TST-BF, TST-BL |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Written with one or more cases per requirement, from the tests of PRs #177 and #180 |
| 0.2 | 2026-12-26 | TST-BF added |
| 0.3 | 2026-12-26 | TST-BF names its tests and passes |
| 0.4 | 2026-12-26 | TST-BK added |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-27 | TST-BL added; TST-AW and TST-BF name the tests of the new default (ARD-V) |
| 0.6.0 | 2026-12-27 | TST-AU turned round and TST-BF without the ways to switch the mode (ARD-W) |
| 0.7.0 | 2026-12-27 | TST-BM added; TST-AT and TST-BL follow ARD-X |
| 0.8.0 | 2026-12-27 | TST-BN added |
| 0.9.0 | 2026-12-28 | TST-BO added |
| 0.9.1 | 2026-12-28 | TST-BO passes |
| 0.9.2 | 2026-12-28 | TST-BO: what must not switch the mode; run again, passes |
