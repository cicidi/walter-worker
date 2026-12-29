---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Test Plan: the project's two files

This is a part of the [test plan](walter-worker-test-plan.md). It tests the [PRD part on the project's two files](../prd/walter-worker-prd-project-files.md) and the [design part](../design/walter-worker-design-project-files.md), in the order of the [plan](../impl-plan/walter-worker-impl-plan-03-project-files.md) (cicidi/walter-worker#286). Identifiers continue from the parent; the last one used was TST-AH.

No case has been run, because no code is written yet. The cases follow the design as it stood at commit `e6caf567`. The tasks IMPL-Z and IMPL-AB wait for the owner's answer to QUES-N of the [parent design](../design/walter-worker-design.md#open-questions). Their cases are written for the recommended answer, and [the last section](#if-ques-n-is-answered-otherwise) says which ones change with another answer.

## Words and test files

*Private file*, *shared file*, *hand-over*, *hidden* and *kind* mean what they mean in the design part. Four more words are used here:

- The *mark* is the file that the hand-over leaves in a session's own folder under `~/.ww/analytics/sessions/` (design DSGN-R).
- A *prepared machine* is a temporary home folder with a catalog, and repositories that the test makes with the real `git`. No test touches the files of a real project.
- The *bench* is a script that is still to be written with IMPL-X, `tests/field/project_files.py`. It starts a real Claude Code or Codex with a home folder of its own, an invented project and the plugin's hooks. A small server on the same machine stands in for the model and keeps every request, so no login is needed. A file has *arrived* when a word that stands only in that file is in a kept request, as many times as the case says. pytest does not collect the bench. It is run as `python tests/field/project_files.py <case>`, and it says so and stops when the agent is not installed.
- *By hand* means a person does the steps that the case names.

The automated tests go into these files. The first three are new.

| Short name | File |
|---|---|
| files | `tests/python/test_project_files.py` |
| context | `tests/hooks/on-private-context.bats` |
| shared | `tests/python/test_shared_file.py` |
| start | `tests/hooks/on-session-start.bats` |
| gate | `tests/python/test_feature_gate.py` |
| check | `tests/python/test_cli_check.py` |
| upgrade | `tests/python/test_upgrade_command.py` |

The column "Before the code" says what the test does when it is written first and run against the program of today. `fails` means it must fail then, which shows that the test can fail. `passes` means it guards something that works today and must go on working.

## Test Cases

### IMPL-W — everything reads both names

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-AI | PRD-AF | a checkout with only `AGENTS.local.md`; one with only `CLAUDE.local.md`; one with both, naming the same feature | every reader gives the same feature in all three: the edit gate, the PR mode and the task gate, the start message, the message before a prompt, the status line, `ww feature`, the lead, the facts of other checkouts, the web and the terminal dashboard, the import of a session, `ww state-update`. With the old name alone each reader's existing tests pass unchanged | files: `test_each_reader_finds_the_feature`, once for each reader and each of the three states; the existing tests of each reader | the old name: passes; the other two: fails | not run |
| TST-AJ | PRD-AF | both names with different texts. The new one names feature A. The old one names feature B and holds a `tracker:` line and a tracker issue. Then the old one names A too | the feature is A. The `tracker:` line of the old file counts, because the new one has none. The tracker issue of the old file does not count while it names B, and counts when it names A | files: `test_the_new_file_counts_and_the_old_one_fills_in`, `test_a_tracker_issue_goes_with_its_feature` | fails | not run |
| TST-AK | PRD-AF | a project that has only `AGENTS.local.md`, with a `tracker:` line in it | `ww tracker resolve --project` gives that tracker and not the one for all projects | `tests/python/test_tracker.py`: `test_the_tracker_line_is_read_from_the_new_file` | fails | not run |
| TST-AL | PRD-AF | a catalog checkout without a feature. An edit of `AGENTS.local.md` and one of `CLAUDE.local.md`: by an edit tool, by a patch of Codex, and through a link | every one of them goes through | gate: `test_an_edit_of_either_private_file_needs_no_feature` | the old name: passes; the new one: fails | not run |
| TST-AM | PRD-AF | walter-worker's blocks stand in a file of each name, beside the user's own text; the page that lists a checkout's files; OpenCode's plugin after either file changed | the purge takes the blocks out of both and leaves the user's text; the page lists the file that is there; the start script is asked again | `tests/python/test_purge.py`: `test_the_blocks_go_from_both_names`; `tests/python/test_local_files.py`: `test_the_page_lists_the_private_file_that_is_there`; `tests/hooks/opencode-rules.bats`: "the start is asked again when AGENTS.local.md changed" | fails | not run |
| TST-AN | PRD-AE, PRD-AQ | the files of the program are searched: `src/`, `hooks/`, `.opencode/`, `skills/`. The new module is loaded by its path, with Python 3.9 and nothing else of the package | an old name stands only in the places on the guard's list; the module loads with the standard library alone | files: `test_only_the_listed_places_name_an_old_file`, `test_the_module_loads_alone` | fails | not run |

### IMPL-X — the private files are handed over, and a failure is seen

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-AO | PRD-AG, PRD-AH | the script is asked for its first text: in a session at the top of a checkout, and in one that started in a subfolder; in a checkout without a private file; with a file that git tracks, and one that belongs to another user | both sessions get the file at the top of the checkout. The text begins with one sentence: whose rules these are, that the user expects them to be followed, the path, and that this file counts where another private file says something else. A last line marks the end. Without a file nothing is printed. The tracked file and the other user's file are left out | context: "the first text is the checkout's file, also from a subfolder", "the first text says whose rules these are and where it ends", "a tracked file and another user's file are not handed over" | fails | not run |
| TST-AP | PRD-AH | the script is asked for its second text. Private files lie in the folder that holds the worktrees, in the home folder, in the main checkout while the session runs in a worktree inside it, and in the subfolder where the session started. Then there is none above | the text holds each of them with its path, the nearest first, and not the checkout's own. It says that a feature named there belongs to other work. The memory notes of the home folder's file are in it. With none above nothing is printed | context: "the second text holds every other private file up to the home folder", "the second text says that a feature above belongs to other work" | fails | not run |
| TST-AQ | PRD-AI | a checkout's file of 12,000 characters; three files above of 6,000 each; a file with a line that takes in another file (`@path`) | each text stops after 9,500 characters, and the whole output of an entry stays under 10,000. The next line says how many characters are missing and in which files. Above, the nearest file is whole and the others share the rest. One sentence says that the file behind `@path` is not included | context: "a long text is cut and says what is missing and where", "the nearest file above comes first when the room is short", "a line that takes in a file is named" | fails | not run |
| TST-AR | PRD-AG | the script runs twice in the same state; once for each source `startup`, `resume`, `clear`, `compact`, `fork`; `hooks/hooks.json` is read | the two outputs are the same bytes. Every source gets the text. There are two entries at the start of a session and two at the start of a helper; the helper's leave out the types `Explore`, `Plan` and `web-fetch` and set `additionalContextLimit`. The entries that were there before, the edit gate among them, are the same bytes as before | context: "two runs in the same state give the same bytes", "every source gets the text"; `tests/analytics/test_hooks.py`: `test_the_private_context_has_entries_of_its_own`, `test_the_older_entries_are_unchanged` | fails | not run |
| TST-AS | PRD-AG, PRD-AF | only an old private file is there: in Claude Code, in Codex, in OpenCode. Then a folder has both names with different texts | for Claude Code the entries print nothing, because it reads that file itself. Codex and OpenCode get the old text in the start message. With both names, both texts reach the agent, and the start says one line with both paths and which file was changed last | context: "an old file is left to Claude Code"; start: "Codex gets an old private file as before", "two private files with different texts are told with both paths" | fails | not run |
| TST-AT | PRD-AJ | the script ran and handed a file over; it ran and found nothing to hand over; it did not run | the mark is in the session's folder in the first two and missing in the third | context: "the mark is left also when there is nothing to hand over" | fails | not run |
| TST-AU | PRD-AJ | a session without the mark, in a catalog checkout with a private file; its first and its second edit; two edits at the same moment; a session with the mark; an edit of the private file itself | the first edit is refused once and the refusal names the private files to read. The second goes through. Of two edits at once at least one is refused, and the next try of each goes through. With the mark nothing is refused. An edit of the private file is never refused | gate: `test_a_missing_hand_over_refuses_the_first_edit_once`, `test_two_edits_at_once_lock_nobody_out`, `test_the_private_file_can_always_be_edited` | fails | not run |
| TST-AV | PRD-AJ | the status line of a session that has a private file of the new name and no mark; of one with the mark | the first says "private context not loaded"; the second says nothing about it | `tests/python/test_draw_status.py`: `test_the_status_line_says_when_the_private_context_was_not_loaded` | fails | not run |
| TST-AW | PRD-AG, PRD-AH | on the bench with Claude Code: a project with a private file in the checkout and one in the folder above, each with a word of its own | each word is in the request exactly once: in the first request; after `/compact`; after a resume; after `/clear`; in a session that started in a subfolder; and in a session in a worktree inside the checkout, where the word of the main checkout's file comes with the second text | bench: `start`, `compact`, `resume`, `clear`, `subfolder`, `worktree` | fails | not run |
| TST-AX | PRD-AG | on the bench: a subagent of the type `general-purpose`; one of the type `Explore`; a teammate inside the lead's process, with five more messages; a teammate in a tmux pane of its own, with five more messages | the first has both words once and the second has none. Each teammate has both words once at its start and still once after the five messages | bench: `subagent`, `explore`, `teammate-inside`. The teammate in a pane by hand: start an agent team in tmux against the bench's server, send it five messages, and count the words in the kept requests | fails | not run |
| TST-AY | PRD-AI, PRD-AG | on the bench: a checkout's file of 12,000 characters, in a catalog project whose feature has facts and a handoff | the request holds the cut text with its note, and the message of `on-session-start.sh` whole beside it. Claude Code's own notice "Output too large" is not there | bench: `long` | fails | not run |
| TST-AZ | PRD-AG | on the bench with Codex: at the start; after Codex shortened its conversation; with a `hooks.json` that got the new entries after the user had approved the hooks; a helper before and after the approval | the private word is there once at the start and once after the shortening. The hooks that were approved before still run without a new approval: an edit without a feature is still refused. The helper has the word after the approval | bench: `codex-start`, `codex-compact`, `codex-gate`, `codex-helper`. The approval itself by hand, with `/hooks` in Codex | fails | not run |
| TST-BA | PRD-AG | OpenCode with walter-worker's plugin, in a checkout that has only `AGENTS.local.md`; then a feature is activated | the first request holds the private text, and the next request after the activation holds the new one | `tests/hooks/opencode-rules.bats`: "OpenCode gets the private file under its new name"; a real OpenCode by hand, as in TST-AH | fails | not run |
| TST-BB | PRD-AJ | on the bench: the script is replaced by one that fails. Then the plugin is switched off, on a machine where `ww setup` put in walter-worker's status line | the first edit is refused once with the paths to read, and the second is made. The status line shows "private context not loaded" | bench: `failed-script`. The status line by hand: switch the plugin off with `/plugin`, start a session, read the line | fails | not run |
| TST-BC | PRD-AG | real sessions with a login, of Claude Code and of Codex, in an invented project. One sentence stands only in `AGENTS.md` and one only in `AGENTS.local.md` | the model repeats both sentences: at the start, after its conversation was shortened, and as a teammate | by hand: ask "which sentences in your instructions name a color?" at each of the three moments, in each agent | cannot run | not run |
| TST-BD | PRD-AG | a real model. A rule that a model does not follow by itself, such as "end every answer with the word `kiwi`", stands in `CLAUDE.local.md` of one project and in `AGENTS.local.md` of another that is the same otherwise. Ten new sessions in each, with the same prompt and the same model; in Claude Code, and in a teammate | the rule from `AGENTS.local.md` is followed in as many sessions as the rule from `CLAUDE.local.md`. When it is followed in fewer, the work stops and the owner decides (design DSGN-Q) | by hand: count the answers that end with the word, write both numbers into the result | cannot run | not run |

### IMPL-Y — new private files get the new name

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-BE | PRD-AE, PRD-AM | a new project in git without a private file: `ww init`, `ww feature activate`, a change of the standing rules, `ww feature start`, which makes a worktree. Then `ww memory refresh` and the autoworker's block, in a home folder without a private file | each place has an `AGENTS.local.md`, and there is no `CLAUDE.md` and no `CLAUDE.local.md` anywhere. `git status --porcelain` shows nothing, in the checkout and in the worktree. The entry in `info/exclude` is there before the file: a write that is stopped in between leaves the entry and no file | `tests/python/test_init_command.py`, `test_claude_adapter.py`, `test_feature_worktree.py`, `test_rules.py`, `test_inject.py`: in each `test_a_new_private_file_gets_the_new_name`; files: `test_git_ignores_the_name_before_the_file_is_made` | fails | not run |
| TST-BF | PRD-AE | a checkout with an old private file, and the same commands; a new worktree made from it; a checkout with both names | the old file is changed, no second file is made and nothing is renamed. The worktree's notes have the name they have in the checkout they come from. With both names the new one is written | files: `test_a_writer_never_moves_a_file`, `test_with_both_names_the_new_one_is_written`; `test_feature_worktree.py`: `test_the_notes_keep_the_name_they_have` | the old file: passes; both names: fails | not run |
| TST-BG | PRD-AM | git tracks a file named `AGENTS.local.md`; a `.gitignore` with the two lines `*` and `!*.md`; a folder that is not in git | in the first two nothing is written and the message says why: tracked, or not ignored. In the third the file is written | files: `test_a_tracked_name_is_never_written`, `test_a_rule_that_takes_the_name_out_stops_the_write`, `test_a_folder_outside_git_is_written` | fails | not run |
| TST-BH | PRD-AN | a new private file is made while a session without the mark runs; then while every running session has the mark | the command says that this session has to be resumed to see the file; then it says nothing of the kind | files: `test_a_new_file_names_the_session_that_cannot_see_it` | fails | not run |

### IMPL-AA — nothing is hidden in silence

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-BI | PRD-AJ | a folder with an `AGENTS.md`, and one of these: a `CLAUDE.md` with text of its own; a `.claude/CLAUDE.md`; a `CLAUDE.local.md` beside it, in the folder that holds the worktrees, or in the home folder; a `CLAUDE.md` in the subfolder where the session starts. Then: a `CLAUDE.md` with the line `@AGENTS.md`, alone and with an old private file beside it; only `~/.claude/CLAUDE.md`; nothing else | `hidden_by` names the file in each of the first group, with its path. It names nothing in the second group | files: `test_hidden_by_names_each_file_that_hides`, `test_a_claude_file_that_takes_agents_in_hides_nothing`, `test_the_users_own_file_hides_nothing` | fails | not run |
| TST-BJ | PRD-AJ | the start of a session in a catalog project whose `AGENTS.md` is hidden; the same folder outside the catalog; a company project in its final form | the user gets one line with the reason and the way out. The model gets one sentence that names the `AGENTS.md` and says to read it before anything is changed. Outside the catalog and in the company project nothing is said | start: "a hidden AGENTS.md is told to the user and to the model", "outside the catalog a hidden AGENTS.md is not told", "a CLAUDE.md that takes AGENTS.md in gives no notice" | fails | not run |
| TST-BK | PRD-AJ | a session in a catalog project where `AGENTS.md` was hidden at the start: its first and second edit. A project with an `AGENTS.md` and no Claude file: an edit that would make `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md`, by an edit tool or a patch of Codex; one that makes a `CLAUDE.md` holding the line `@AGENTS.md`; the same edits in a project without an `AGENTS.md`, and outside the catalog | the first edit is refused once with the sentence of TST-BJ, and the second goes through. Making one of the three files is refused, and the refusal names the right file. The one with `@AGENTS.md` is let through, and so are all of them in a project without an `AGENTS.md` and outside the catalog | gate: `test_a_hidden_agents_file_refuses_the_first_edit_once`, `test_a_new_claude_file_is_refused_beside_agents`, `test_a_claude_file_that_takes_agents_in_may_be_made`, `test_without_agents_a_claude_file_may_be_made` | fails | not run |
| TST-BL | PRD-AJ | `ww check` on a prepared machine with one project for each finding: a file that hides `AGENTS.md` in a second checkout and in the folder above; a `CLAUDE.md` in a subfolder; a stand-in `claude` that reports version 2.1.280, alone and beside a newer one; the setting "Project instructions" on `claude-md` and on `managed-only`; a private file that git tracks, and one that it does not ignore; two private files with different texts; an `AGENTS.md` that does not name `AGENTS.local.md`; a company project whose `CLAUDE.md` lacks the two lines; a project without a kind; the plugin off, `disableAllHooks` set, an installed plugin without the entries. Then a clean project, and a machine with only `~/.claude/CLAUDE.md` | each finding is named with its path and what to do; with two versions the older one counts. The setting `claude-md-and-agents-md` is recommended and not set. No file on the machine has changed. The clean project and the user's own file give no finding | check: the tests whose name begins with `test_project_files_`, one for each finding, and `test_project_files_changes_nothing` | fails | not run |
| TST-BM | PRD-AJ | on the bench with Claude Code, in a catalog project: an `AGENTS.md` and a left-over `CLAUDE.local.md`; then the stand-in model asks to write a `CLAUDE.md`; then a `CLAUDE.md` is put there by `git merge` and a new session starts | the first request holds the sentence that names the `AGENTS.md`. The write is refused. The new session is told about the file that the merge brought | bench: `hidden`, `make-claude-file`, `merged-claude-file` | fails | not run |

### IMPL-Z — `ww upgrade` moves the private files

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-BN | PRD-AK, PRD-AO | a prepared machine: a catalog project with two worktrees, and an old private file in each, in the folder that holds them, in a subfolder and in the home folder, one of them empty. `ww upgrade` runs with no terminal | every file has the new name and the same bytes, and no old name is left. No question was asked. The report lists each as old path and new path, and the exit code is 0. `~/.ww/backups/<time>-project-files/` holds the old bytes, and only the user can read it | upgrade: `test_every_private_file_gets_its_new_name`, `test_the_copies_are_the_users_alone` | fails | not run |
| TST-BO | PRD-AK, PRD-AO | one folder for each row of the table of design DSGN-T: both names with the same bytes; both with different texts; a link under the old name, and one under the new; an old file that git tracks; a new name that git tracks; a folder that cannot be written | the old one is removed after a copy; nothing is changed and the report gives the command that shows the difference; nothing is changed and the link is named with where it leads; nothing is changed; an error of its own, the exit code is 1 and the old file stays; nothing is changed and the reason is given | upgrade: `test_each_row_of_the_table`, once for each row | fails | not run |
| TST-BP | PRD-AM | a repository whose `.gitignore` names only the old file, with a second worktree; one whose `.gitignore` takes the name out again; a private file in a folder above that lies in another repository; a checkout that is a submodule; a folder outside git | after the move `git status --porcelain` shows no `AGENTS.local.md`, in the original and in the worktree, the `.gitignore` is unchanged, and `info/exclude` has the entry. With the rule that takes the name out nothing is moved. The other repository does not show the file either. The submodule's entry is in its own list. Outside git the file is moved | upgrade: `test_the_new_name_is_ignored_in_every_worktree`, `test_a_rule_that_takes_the_name_out_stops_the_move`, `test_a_file_above_is_ignored_by_the_repository_around_it`, `test_a_submodule_has_its_own_list` | fails | not run |
| TST-BQ | PRD-AO | the machine of TST-BN: `ww upgrade --dry-run`; then a real run; then a second real run | after `--dry-run` nothing has changed: no file in the projects, no line in `info/exclude`, nothing under `~/.ww`. It lists what the real run then does. The second run changes nothing | upgrade: `test_dry_run_changes_nothing_and_lists_the_real_run`, `test_a_second_run_changes_nothing` | fails | not run |
| TST-BR | PRD-AO | a run that is stopped after each step in turn: after the entry for git, after the copy, after the new name was given, before the old name is removed. The same on a disk that refuses hard links | after each stop every line of the old file is in the new file, the old file or both, and the new name never holds half a file. The next run finishes the move. Without hard links the result is the same | upgrade: `test_a_run_stopped_at_each_step_loses_no_line`, `test_the_next_run_finishes_a_stopped_one`, `test_without_hard_links_no_half_file` | fails | not run |
| TST-BS | PRD-AN | a prepared machine where one thing is old, in turn: a running session of Claude Code without the mark; a running session of Codex without it; the installed plugin of Claude Code, and that of Codex, without `on-private-context.sh`; the checkout whose plugin OpenCode loads; a list of sessions that cannot be read. Then nothing is old | in each case no file is moved, and the report names what is old and what the user does about it. With nothing old the files are moved | upgrade: `test_one_older_session_stops_the_whole_run`, `test_an_older_plugin_stops_the_whole_run`, `test_an_older_opencode_checkout_stops_the_whole_run`, `test_an_unreadable_list_of_sessions_moves_nothing` | fails | not run |
| TST-BT | PRD-AN | the edit gate as it was at commit `5d5f66bd`, taken from git, in a checkout that waits and still has its old private file. Then, after a move, an older `ww` writes a new `CLAUDE.local.md` beside the new file | the old gate lets the edit through. After the write both files are read, no line of either is gone, and the next start of a session names both | upgrade: `test_an_older_gate_still_lets_an_edit_through_while_the_machine_waits`; files: `test_what_an_older_program_writes_is_read_too` | the gate: passes; the rest: fails | not run |
| TST-BU | PRD-AP | a moved private file with a `@path` line; a shared file that still names `CLAUDE.local.md`; `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md` with a line that names an old file; Codex installed; one row that is an error | the report has its four parts and names each of these lines. The two files of the user are the same bytes as before. The approval in Codex stands under what is still to be done. The exit code is 1 | upgrade: `test_the_report_names_what_to_look_at`, `test_the_users_own_files_are_only_read` | fails | not run |
| TST-BV | PRD-AK, PRD-AE | a machine with old private files that only gets a new plugin: the start of a session, `ww feature activate`, a change of the rules, `ww init`. Then the last old file is moved | none of them moves or renames a file. The start tells the user how many old files there are and to run `ww upgrade`. After the move it says nothing | start: "old private files are counted and ww upgrade is named", "nothing is said when no old private file is left"; files: `test_a_writer_never_moves_a_file` | fails | not run |
| TST-BW | PRD-AO | after a move, a line is added to a new file; then `ww restore project-files` | every old file is back in its place with its old bytes. The report of the move lists the new files, which the user then deletes | upgrade: `test_restore_puts_the_old_files_back` | fails | not run |
| TST-BX | PRD-AR | the uninstaller, on a machine with moved private files | it lists the private files it knows. It says that no agent reads `AGENTS.local.md` by itself, that Claude Code reads such notes under the name `CLAUDE.local.md`, and that a file of that name hides `AGENTS.md`. It renames nothing | `tests/setup/test_uninstall.bats`: "the uninstaller says where the private files are and renames none" | fails | not run |
| TST-BY | PRD-AK | a file of each name with the old `INITIATIVE` markers | `ww upgrade` rewrites the markers in both, before anything is moved | `tests/python/test_marker_migration.py`: `test_the_markers_are_rewritten_under_both_names` | the old name: passes; the new one: fails | not run |

### IMPL-AB — the shared file, by the kind of the project

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-BZ | PRD-AL | a catalog project with a committed `CLAUDE.md`: without a kind; with a kind that is neither word; with `--yes`; with no terminal; at a terminal with the answer `personal`; after `ww project edit --kind company`; after an older `ww` wrote the catalog and dropped the field; a project without a committed `CLAUDE.md` | in the first four there is no branch, and the report names the project and the command that sets the kind. At the terminal the question comes once for the project, with its team and owners beside it, and the answer is in the catalog. The command sets it. After the field was dropped the question comes again. The last project is not asked | shared: `test_without_an_answer_nothing_is_done`, `test_yes_is_no_answer`, `test_the_kind_is_asked_once_and_kept`, `test_a_dropped_kind_is_asked_again` | fails | not run |
| TST-CA | PRD-AL, PRD-AO | a personal project whose default branch has, in turn: a `CLAUDE.md` with text and no `AGENTS.md`; a `CLAUDE.md` that holds only `@AGENTS.md`; both with text of their own; a link under either name; a `CLAUDE.md` that git does not track. In the first two, an `AGENTS.md` or a `CLAUDE.md` that names `CLAUDE.local.md` | one commit that renames the file; one that removes it; no commit, and the project is named, in the last three. The same commit names `AGENTS.local.md` in the lines that named the old private file, and every other line is the same bytes | shared: `test_each_row_of_a_personal_project`, `test_the_commit_names_the_new_private_file` | fails | not run |
| TST-CB | PRD-AL, PRD-AP | a personal project that could be moved, with one obstacle in turn: an old private file in another worktree; one in the folder that holds the worktrees, which is not above the main checkout; one in a subfolder; a `CLAUDE.md` in a subfolder; a `.claude/CLAUDE.md`; a stand-in `claude` of version 2.1.280; the setting on `claude-md`, and on `managed-only`; the plugin of Claude Code that reads `AGENTS.md` switched off | there is no commit in any of them, and the report names the obstacle with its path. Without an obstacle the commit is made, and the report says what other people of the project will notice | shared: `test_each_obstacle_stops_the_commit`, once for each; `test_the_report_says_what_others_notice` | fails | not run |
| TST-CC | PRD-AL | a company project with a `CLAUDE.md`; a second run; a `CLAUDE.md` that already has one of the two lines; a company project without a `CLAUDE.md`; one with the obstacles of TST-CB | the commit adds the two lines at the end, and the bytes before them are the same. The second run makes no commit. A line that is there is not added again. Without a `CLAUDE.md` nothing is done. The obstacles stop nothing. No text is moved, and `.gitignore` is the same in the commit and in the checkout | shared: `test_a_company_file_only_gets_the_two_lines`, `test_a_second_run_adds_no_line`, `test_a_company_project_has_no_obstacles` | fails | not run |
| TST-CD | PRD-AO | a personal and a company project, each cloned from a bare repository. The user's checkout is on another branch, with a changed file, a staged file, an untracked file and one stash. Then: a branch `chore/agents-md` is already there; a commit hook that refuses; a repository without a remote; a run that is stopped after the temporary worktree was made | the checkout is the same before and after: its branch, its commit, its index, `git status --porcelain` and `git stash list`, and `git stash` still works. The new branch starts at the remote's default branch as last fetched, not at the checkout's commit. It has no upstream, and the bare repository has no new branch or commit. `git worktree list` shows no temporary worktree. The branch that was there is left and named. After the hook's refusal there is no branch and no worktree, and the report shows what the hook said. Without a remote the branch starts at the branch that is checked out. The next run names what a stopped one left | shared: `test_the_users_checkout_is_untouched`, `test_the_branch_starts_at_the_default_branch_and_follows_none`, `test_nothing_is_pushed`, `test_a_branch_of_that_name_is_left_alone`, `test_a_refusing_hook_leaves_nothing`, `test_a_stopped_run_is_named_by_the_next` | fails | not run |
| TST-CE | PRD-AL | a branch that was cut before the move and changed `CLAUDE.md`, by one line and by most of its lines. The branch `chore/agents-md` is merged into the default branch, and then the older branch is merged | the changes of the older branch are in `AGENTS.md`, there is no `CLAUDE.md`, and both merges end without a conflict | shared: `test_a_branch_cut_before_the_move_merges_into_the_new_file` | fails | not run |
| TST-CF | PRD-AL, PRD-AP | a personal project that is not in git, with a `CLAUDE.md` | the file has the new name, the backup holds the old one, and the report says so | shared: `test_a_project_outside_git_is_copied_and_changed` | fails | not run |
| TST-CG | PRD-AL, PRD-AG | on the bench with Claude Code: a company project in its final form, with `CLAUDE.md`, `AGENTS.md` and `AGENTS.local.md`, each with a word of its own. A session at the top, a subagent, a session in a subfolder, and one with an old `CLAUDE.local.md` beside the three | at the top and in the subagent each of the three words is in the request once. From the subfolder the request holds the word of `CLAUDE.md` with its sentence, and the private word by the hand-over. With the old private file nothing is missing, and no notice about a hidden file is given | bench: `company`, `company-subagent`, `company-subfolder`, `company-old-private` | fails | not run |

### IMPL-AC, IMPL-AD and IMPL-AE — the words, the owner's machine, this repository

| ID | Covers | Given | Expect | How it runs | Before the code | Result |
|---|---|---|---|---|---|---|
| TST-CH | PRD-AQ | the repository after IMPL-AC is searched; `ww init` in a project with a `CLAUDE.md` and no `AGENTS.md`; the template of a project's shared rules | the old names stand only in the module, the move, company projects, their tests, the texts about them, this repository's own shared files and the histories. `ww init` no longer prints the command that makes a `CLAUDE.md`. The template names `AGENTS.local.md` | files: `test_only_the_listed_places_name_an_old_file`, with its shorter list; `tests/python/test_init_command.py`: `test_init_prints_no_command_for_a_claude_file`; `tests/python/test_templates.py`: `test_the_template_names_the_new_private_file` | fails | not run |
| TST-CI | PRD-AK, PRD-AL, PRD-AM, PRD-AN | the owner's machine, after TST-BC and TST-BD passed. `ww upgrade --dry-run`; the owner reads the list and says the kind of each project; then the real run | the list holds every private file the owner knows of. After the real run no repository of the catalog shows `AGENTS.local.md` in `git status`. Every session that ran before can still edit. `ww check` has no finding in `project files`, or the owner knows each one. Nothing was pushed | by hand, with the owner: run the two commands, then `git status --porcelain` in every checkout of the catalog, then `ww check` | cannot run | not run |
| TST-CJ | PRD-AL | this repository, last of all. Before the branch is merged: `ww check`. After the merge: a session of Claude Code in the main checkout and one in a worktree | before, `ww check` names no old private file in any checkout of the repository or above one. After, both sessions repeat a rule that stands only in `AGENTS.md`. `tests/python/test_repo_hygiene.py` asks for no `CLAUDE.md` | by hand for the two sessions; `tests/python/test_repo_hygiene.py`: `test_the_repository_has_no_claude_file` | fails | not run |

## Where the design is silent

In eight places the design does not say what happens. Seven cases below take one reading each, so that the test can be written, and one waits. When the author decides otherwise, the case changes with the design.

| Case | The reading it takes |
|---|---|
| TST-AU, TST-BS | In Codex the mark is left by `on-session-start.sh`, because that script hands the text over there, and Codex does not run a new entry before the user approved it. A session of OpenCode keeps no folder: it is never refused for a missing mark and never counts as older |
| TST-AU | The first edit is refused only when there is a private file to read |
| TST-AV | The status line speaks only when a private file of the new name is there. A session from before the change has no mark and still has its text, from Claude Code itself |
| TST-BI | No reading is taken here. With the user's setting on `claude-md-and-agents-md` Claude Code reads `AGENTS.md` beside any Claude file, and the design does not say whether `hidden_by` knows that. If it does not, the notices go on after the user took the recommended way out. A case is added when the design says which |
| TST-BK | Making a `CLAUDE.md` in a subfolder is refused like one at the top, because a session that starts there loses the rules of the top |
| TST-CB | A `CLAUDE.md` in a subfolder counts when git tracks it, in the commit the branch starts from or in any checkout |
| TST-CD | When the remote's default branch cannot be told, there is no commit and the report names the project. This happens in a repository made with `git init` and `git remote add`, after the remote renamed its default branch, and with two remotes |
| TST-BD | Ten sessions for each file. The design says "several" |

## Test Execution Order

The tests of a task are written before its code, and those marked `fails` have to fail then. They are run again when the task is done, together with every case of the tasks before it.

| Step | Task | Cases | What has to hold before the next step |
|---|---|---|---|
| 1 | IMPL-W | TST-AI to TST-AN | all pass; the cases marked `passes` passed before the code too |
| 2 | IMPL-X | TST-AO to TST-BB | all pass, TST-AZ with the user's approval done by hand |
| 3 | before IMPL-Z is merged | TST-BC, TST-BD | both pass. They need only the hand-over, so they are run here and not left for IMPL-AD: every commit on `master` is a version that other users get, and IMPL-Z gives them the command that moves files |
| 4 | IMPL-Y and IMPL-AA, in either order | TST-BE to TST-BH; TST-BI to TST-BM | all pass |
| 5 | IMPL-Z | TST-BN to TST-BY | all pass; TST-BR before any other case of the step is trusted |
| 6 | IMPL-AB | TST-BZ to TST-CG | all pass |
| 7 | IMPL-AC | TST-CH, and every case above once more | all pass |
| 8 | IMPL-AD | TST-BC and TST-BD once more, then TST-CI | the owner said yes to the list of `--dry-run` |
| 9 | IMPL-AE | TST-CJ | passes |

Inside a step the order does not matter. The test files share no state, and each case makes its own prepared machine. `bats tests/setup/` runs first, as the parent test plan says.

## Expected Pass Threshold

Every automated case passes on the system the work is done on, Linux or macOS (walter-worker ARD-N). A bench case passes with the versions of Claude Code and Codex that are installed that day, and its result names them. Every case by hand passes before the real run of TST-CI. TST-BD is a stop: when the rule from `AGENTS.local.md` is followed in fewer sessions, nothing is moved on the owner's machine until the owner decided.

## What no program can test

- Whether a real model follows a handed-over rule as strictly as one from Claude Code's own file (TST-BD), and whether it repeats the two sentences (TST-BC). Both need a login and a person who counts.
- A teammate in a tmux pane (TST-AX), the approval of new hooks in Codex (TST-AZ), and the status line of a session whose plugin is off (TST-BB). A person does these steps; the bench keeps the requests.
- The owner's machine (TST-CI) and this repository's own checkouts (TST-CJ).
- A session with all hooks switched off. No hook runs there and the status line is off too, so only `ww check` tells (TST-BL).
- Cursor. Nobody tried it, and it gets only the sentence in `AGENTS.md`.
- What a colleague's machine does after a personal project's `CLAUDE.md` is gone, and whether a service that reviews pull requests with Claude reads `AGENTS.md`. The report says both; no test can look there.
- Whether Claude Code shows a hook's line for the user on the screen. The tests look at what the hook prints.

## If QUES-N is answered otherwise

| The owner says | Cases that change |
|---|---|
| the change of a shared file may not be a commit | TST-CA to TST-CE; the state that the change is left in has to be designed again first |
| only the checkout's own private file is handed over | TST-AP goes; TST-AQ, TST-AW, TST-AX and TST-CG lose the word of the file above |
| the files move without a command | TST-BV changes, and TST-BN to TST-BS are run from the place that moves them |

## Traceability

| Requirement | Cases |
|---|---|
| PRD-AE | TST-AN, TST-BE, TST-BF, TST-BV |
| PRD-AF | TST-AI, TST-AJ, TST-AK, TST-AL, TST-AM, TST-AS |
| PRD-AG | TST-AO, TST-AR, TST-AS, TST-AW, TST-AX, TST-AY, TST-AZ, TST-BA, TST-BC, TST-BD, TST-CG |
| PRD-AH | TST-AO, TST-AP, TST-AW |
| PRD-AI | TST-AQ, TST-AY |
| PRD-AJ | TST-AT, TST-AU, TST-AV, TST-BB, TST-BI, TST-BJ, TST-BK, TST-BL, TST-BM |
| PRD-AK | TST-BN, TST-BO, TST-BV, TST-BY, TST-CI |
| PRD-AL | TST-BZ, TST-CA, TST-CB, TST-CC, TST-CE, TST-CF, TST-CG, TST-CI, TST-CJ |
| PRD-AM | TST-BE, TST-BG, TST-BP, TST-CI |
| PRD-AN | TST-BH, TST-BS, TST-BT, TST-CI |
| PRD-AO | TST-BN, TST-BO, TST-BQ, TST-BR, TST-BW, TST-CA, TST-CD |
| PRD-AP | TST-BU, TST-CB, TST-CF |
| PRD-AQ | TST-AN, TST-CH |
| PRD-AR | TST-BX |

The six goals of the PRD part: one pair of files, TST-BC; nothing a person wrote is lost, TST-BR and TST-BO; private text stays private, TST-BP and TST-BG; work goes on, TST-BT and TST-BS; nobody loses rules without being told, TST-BJ, TST-BK and TST-BB; a company's file is never taken for the user's own, TST-BZ and TST-CD.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | First version: TST-AI to TST-CJ, none run (cicidi/walter-worker#286) |
