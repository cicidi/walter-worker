---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Analytics Dashboard — Test Plan: live sessions

This is a part of the [test plan](analytics-dashboard-test-plan.md). It holds the cases for PRD-CA to PRD-CX, and later ones for PRD-H, PRD-I, and PRD-M, of the [PRD part](../prd/analytics-dashboard-prd-live-sessions.md).

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as TST-G, refers to the entry file.

The Result column has the form DSGN-CL of the [design part](../design/analytics-dashboard-design-live-sessions.md) gives. A result is written only after the case was run.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-CA** | PRD-CA | The home page leads to both parts, old addresses lead on, and a spec page gets the way back | `tests/python/test_web_site.py` | pass 2026-12-13 |
| **TST-CB** | PRD-CB | The running list decides who is open; a session that left it is closed with the time it closed | `tests/python/test_dashboard_v2.py` `test_a_session_that_left_the_running_list_is_closed` | pass 2026-12-13 |
| **TST-CC** | PRD-CC | A session without an event for 48 hours is left out, whether it runs or not | `tests/python/test_dashboard_v2.py` `test_a_session_silent_for_two_days_is_taken_as_closed` | pass 2026-12-13 |
| **TST-CD** | PRD-CD | Real replies, shortened, give the right kind of ready or none; a busy session is working whatever its last reply said, TST-DS | `tests/analytics/test_hooks.py` `test_a_reply_that_finishes_the_work_says_what_it_is_ready_for`; `tests/python/test_dashboard_v2.py` `test_a_session_whose_work_is_finished_is_ready` | pass 2026-12-13 |
| **TST-CE** | PRD-CE | By hand in a browser, with real sessions: the four columns stand in order, and the view survives a reload. TST-CY is the automated case, TST-DT | By hand on a local port with real sessions | pass 2026-12-13 |
| **TST-CF** | PRD-CF | The window, the turn, and the counts of a running session are right | `tests/python/test_dashboard_v2.py` `test_a_running_session_says_which_tmux_pane_it_is_in`, `test_live_sessions_add_what_happened_since_the_last_stop` | pass 2026-12-13 |
| **TST-CG** | PRD-CG | The question with its answers, the last reply, and the last prompt are recorded and kept; a message of Claude Code's own does not replace the prompt | `tests/analytics/test_hooks.py` `test_the_live_state_keeps_the_last_prompt`, `test_a_choice_dialog_records_its_question_and_answers` | pass 2026-12-13 |
| **TST-CH** | PRD-CH | The part of the page that draws the sessions holds no call that changes anything (the test reads the source text) | `tests/python/test_dashboard_v2.py` `test_the_sessions_page_watches_the_live_states` | pass 2026-12-13 |
| **TST-CI** | PRD-CI | The context share follows the last reply, leaves subagents out, and a compaction is named until the next reply | `tests/python/test_dashboard_v2.py` `test_the_context_of_a_session_is_read_from_the_end_of_its_transcript`, `tests/browser/test_pages.py` `test_a_row_says_when_the_context_was_just_compacted` | pass 2026-12-14 |
| **TST-CJ** | PRD-CJ | The spec edited last wins over the folder's marker; with neither there is no feature | `tests/python/test_spec_progress.py` `test_the_spec_edited_last_names_the_feature`; `tests/analytics/test_hooks.py` `test_the_live_state_keeps_the_spec_written_last` | pass 2026-12-13 |
| **TST-CK** | PRD-CK | The lines of `CLAUDE.local.md` are those of the checkout the session works in; a missing file is missing, not 0 | `tests/python/test_spec_progress.py` `test_the_rule_file_is_that_of_the_checkout` | pass 2026-12-14 |
| **TST-CL** | PRD-CL | Documents, decisions, and questions are counted with struck rows, parts, and both languages | `tests/python/test_spec_progress.py` `test_documents_decisions_and_questions_are_counted` | pass 2026-12-13 |
| **TST-CM** | PRD-CM | Tasks and tests are counted by their marks, and unmarked ones are told apart from undone ones | `tests/python/test_spec_progress.py` `test_tasks_and_tests_are_counted_by_their_marks` | pass 2026-12-13 |
| **TST-CN** | PRD-CN | Each stage follows from the counts | `tests/python/test_spec_progress.py` `test_the_stage_follows_from_the_counts` | pass 2026-12-13 |
| **TST-CO** | PRD-CO | An uncommitted change of a document changes the counts at the next request, and the pages are then out of date | `tests/python/test_spec_progress.py` `test_a_change_shows_at_the_next_request` | pass 2026-12-13 |
| **TST-CP** | PRD-CP | In a trial run the implement skill marks a finished task done | By hand, after IMPL-CJ | not run |
| **TST-CQ** | PRD-CQ | By hand in a browser: every page has the colors of the theme. TST-DD measures the contrast | By hand on a local port | pass 2026-12-13 |
| **TST-CR** | PRD-CR | The groups and their order are those of DSGN-CN (the test reads the source text; TST-CT uses the column) | `tests/python/test_dashboard_v2.py` `test_the_navigation_groups_the_pages` | pass 2026-12-13 |
| **TST-CS** | PRD-CS | A typed skill and a loaded one are added, a command that is no skill is left out, and a resumed session's copy counts once | `tests/python/test_dashboard_v2.py` `test_a_skill_counts_when_it_is_typed_and_once_when_resumed` | pass 2026-12-13 |
| **TST-CT** | PRD-B, PRD-CR | Each of the eleven pages opens at two window widths without an error and is loaded and drawn once, and the left column leads to every one | `tests/browser/test_pages.py` `test_every_page_opens`, `test_a_page_is_drawn_once`, `test_the_left_column_leads_to_every_page` | pass 2026-12-13 |
| **TST-CU** | PRD-C | A page whose data cannot be loaded says so and can be tried again; a memory store that cannot be read is named and not shown as zero | `tests/browser/test_pages.py` `test_a_page_whose_data_fails_says_so`, `test_a_lesson_store_that_fails_is_said_and_not_shown_as_zero` | pass 2026-12-13 |
| **TST-CV** | PRD-CA | The home page leads to the dashboard and the specs, and an address from before leads on | `tests/browser/test_pages.py` `test_the_home_page_leads_to_both_parts` | pass 2026-12-13 |
| **TST-CW** | PRD-B, PRD-E | The Overview shows the figures of the known data; a filter narrows every page and can be cleared | `tests/browser/test_pages.py` `test_the_overview_shows_the_recorded_figures`, `test_a_filter_narrows_every_page_and_can_be_cleared` | pass 2026-12-13 |
| **TST-CX** | PRD-CB | A session that opens, changes state, or closes is seen on the open page within five seconds; when the server fails the last states stay; no running session is said | `tests/browser/test_pages.py` `test_the_live_page_follows_the_sessions_without_a_reload`, `test_the_live_page_keeps_the_last_states_when_the_server_fails`, `test_no_running_session_is_said` | pass 2026-12-13 |
| **TST-CY** | PRD-CE | The four columns hold the sessions of their state, the view survives a reload, and a closed session leaves the columns and stays in the view by project | `tests/browser/test_pages.py` `test_the_view_by_state_holds_the_same_sessions_and_is_kept` | pass 2026-12-13 |
| **TST-CZ** | PRD-CF, PRD-CG, PRD-CI, PRD-CJ, PRD-CK, PRD-CL, PRD-CM, PRD-CN | A row shows the session's figures, both sides' last words, its feature with the link to its pages, and the counts of its spec | `tests/browser/test_pages.py` `test_a_running_session_shows_its_figures_and_its_feature` | pass 2026-12-13 |
| **TST-DA** | PRD-CL, PRD-CM | Tasks and tests without a mark are shown as unmarked, without a score, and a missing decision history as an empty tile | `tests/browser/test_pages.py` `test_what_has_no_mark_is_not_shown_as_undone` | pass 2026-12-13 |
| **TST-DB** | PRD-CO | A changed document changes the counts on the open page, and the pages are then called out of date | `tests/browser/test_pages.py` `test_the_spec_counts_follow_the_documents` | pass 2026-12-13 |
| **TST-DC** | PRD-CO, PRD-D | A script in a spec page of a branch runs, but gets no data and changes nothing; the page's own style and the way back work | `tests/browser/test_pages.py` `test_a_spec_page_cannot_reach_the_dashboard` | pass 2026-12-13 |
| **TST-DD** | PRD-CQ | Every text on the board has a contrast of at least 4.5 to 1 | `tests/browser/test_pages.py` `test_the_row_of_a_session_can_be_read_on_its_ground` | pass 2026-12-13 |
| **TST-DE** | PRD-G | The history lists, sorts, and opens sessions, and a column keeps the width it is dragged to | `tests/browser/test_pages.py` `test_the_history_lists_sorts_and_opens_sessions`, `test_a_column_keeps_the_width_it_is_dragged_to` | pass 2026-12-13 |
| **TST-DF** | PRD-CS | Skills come first, then MCP servers, then the built-in tools, each with its counts; installed skills that were never used are named, and the time of a tool is the median of the calls that have one (`test_installed_skills_nobody_used_are_named`, `tests/python/test_dashboard_v2.py` `test_the_time_of_a_tool_is_the_median_of_the_calls_that_have_one`) | `tests/browser/test_pages.py` `test_skills_come_first_then_mcp_then_tools` | pass 2026-12-13 |
| **TST-DG** | PRD-B | A figure and the text beside it have a gap, so that 16 sessions, last used 5 months ago, cannot be read as 165 months | `tests/browser/test_pages.py` `test_a_figure_and_the_next_column_never_read_as_one`, `test_no_two_columns_touch` | pass 2026-12-13 |
| **TST-DH** | PRD-B, PRD-D | The file tree opens down to a file, a project opens its sessions, the health page gives each share over the last 30 days and over all time, and a switched rule is written to the file; a folder an agent listed still opens (`test_a_folder_an_agent_listed_still_opens`) | `tests/browser/test_pages.py` `test_the_file_tree_opens_down_to_a_file`, `test_a_project_opens_its_sessions_and_filters_every_page`, `test_data_health_gives_the_share_of_each_field`, `test_a_rule_is_switched_and_the_file_follows` | pass 2026-12-13 |
| **TST-DI** | PRD-B, PRD-D | Insights and Memory show the recorded figures, tokens and cost stand under the model that gave each reply, a lesson is found, a skill changes its state, and a draft is approved or rejected | `tests/python/test_dashboard_v2.py` `test_tokens_stand_under_the_model_that_used_them`; `tests/browser/test_pages.py` `test_the_insights_show_the_recorded_figures`, `test_memory_shows_its_stages_and_finds_a_lesson`, `test_a_skill_changes_state_and_a_draft_is_decided` | pass 2026-12-13 |
| **TST-DJ** | PRD-CT | On a copy of the real database every page opens, and the totals at its head equal a plain count | `tests/browser/test_pages.py` `test_the_pages_hold_on_a_copy_of_the_real_data` | pass 2026-12-13 |
| **TST-DK** | PRD-CB, PRD-CD, PRD-CF, PRD-CM | Closing a session does not undo a newer event; a question about code is not ready; a web address is recorded without its question part; marks are read in every form of the standard | `tests/python/test_dashboard_v2.py` `test_closing_a_session_does_not_undo_a_newer_event`; `tests/analytics/test_hooks.py` `test_a_reply_that_finishes_the_work_says_what_it_is_ready_for`, `test_the_live_state_says_what_the_session_is_doing`; `tests/python/test_spec_progress.py` `test_the_other_forms_of_a_mark` | pass 2026-12-13 |
| **TST-DL** | PRD-CO | The pages of a checkout open only under the name the board gave it, and an address outside its folder of pages is refused | `tests/python/test_spec_progress.py` `test_a_checkout_named_by_the_board_has_its_pages` | pass 2026-12-13 |
| **TST-DM** | PRD-CU | The rule file comes first, then the spec documents, the counts, and the bars; every kind has a color and a sign of its own; a missing file is an empty tile, and only the document with the outdated page has the dot | `tests/browser/test_pages.py` `test_each_file_is_a_tile_of_its_own_look` | pass 2026-12-14 |
| **TST-DN** | PRD-CM, PRD-CU | Each bar has a stretch for each state, as long as its share | `tests/browser/test_pages.py` `test_the_bar_has_a_stretch_for_each_state` | pass 2026-12-14 |
| **TST-DO** | PRD-CF | The tmux place is said as a screen counted from 1, with the window only when it is not the first | `tests/browser/test_pages.py` `test_the_tmux_place_is_said_in_words` | pass 2026-12-14 |
| **TST-DP** | PRD-CV | Each tile opens its file from the disk with the full path at the top, also the rule file and also when no page is built; a missing file opens nothing | `tests/browser/test_pages.py` `test_each_tile_opens_the_file_on_the_disk` | pass 2026-12-14 |
| **TST-DQ** | PRD-CV | The file is read anew each time, HTML in it is not run, and no other file can be reached by a path or a link | `tests/python/test_local_files.py` | pass 2026-12-14 |
| **TST-DR** | PRD-CR | In the left column a group is larger than its pages and has a band; its pages start further right and hang on a line that ends at the last one; a narrow window has no lines | `tests/browser/test_pages.py` `test_the_left_column_is_drawn_as_a_tree` | pass 2026-12-14 |
| **TST-DV** | PRD-CO | No file under `/checkouts/` or `/specs/` reaches the dashboard, an SVG with a script included | `tests/browser/test_pages.py` `test_a_spec_page_cannot_reach_the_dashboard`, `tests/python/test_web_site.py` `test_every_file_of_a_spec_site_is_kept_apart` | pass 2026-12-14 |
| **TST-DS** | PRD-CD | A statement that waits for the user's word is a question, an offer is not; a thing merged already, or a question beside another one, does not make the work ready | `tests/analytics/test_hooks.py` `test_a_statement_that_waits_for_the_user_is_a_question`, `test_only_a_question_for_the_last_step_makes_the_work_ready` | pass 2026-12-14 |
| **TST-DW** | PRD-CJ | The last change names the feature before the folder does, also when its worktree has gone; a `spec` document has a tile and counts as a design; a reply is shown without Markdown marks | `tests/python/test_spec_progress.py` `test_the_last_change_names_the_feature_before_the_folder_does`, `test_a_single_spec_document_is_shown_and_stands_for_the_design`; `tests/browser/test_pages.py` `test_a_row_reads_well_and_names_the_work_by_its_last_change` | pass 2026-12-14 |
| **TST-DT** | PRD-CE | A repository and the checkouts beside it are one project on the board, in the recorded sessions, and in the file tree, where each checkout keeps its folder | `tests/browser/test_pages.py` `test_the_checkouts_of_a_project_stand_in_one_group`, `test_each_checkout_of_a_project_keeps_its_folder_in_the_file_tree`; `tests/python/test_analytics_normalize.py` `test_project_from_cwd`, `test_sessions_recorded_under_the_folder_of_checkouts_join_their_project` | pass 2026-12-14 |
| **TST-DU** | PRD-CB | What a script ran, and a trial in a temporary folder, stands apart and can be shown; a conversation, a session the user took over, and one without a mark are never set apart; the figures of the pages count the user's sessions only | `tests/python/test_scripted.py`; `tests/python/test_dashboard_v2.py` `TestWhatAScriptRan`; `tests/browser/test_pages.py` `test_what_a_script_ran_stands_apart` | pass 2026-12-14 |
| **TST-DX** | PRD-B | A session counts as lost only when every attempt to capture it failed; the page lists the notes each active feature hands to a new session, says why there are none, and says when it is switched off. Only a summary that the session shows is counted. Every figure has the same total of sessions | `tests/python/test_dashboard_v2.py` `test_only_a_session_that_never_got_through_is_lost`, `test_the_notes_a_new_session_is_handed`, `test_a_summary_is_the_one_the_session_shows`, `test_every_figure_counts_the_same_sessions`; `tests/browser/test_pages.py` `test_memory_says_what_a_new_session_is_handed` | pass 2026-12-14 |
| **TST-DY** | PRD-B | Only sessions that used a skill an agent wrote count as reuse, a skill nobody used adds nothing to the score, a decided draft does not wait, an active skill that is not installed is named, and a bar has the color of its tone | `tests/python/test_dashboard.py` `TestEvolutionCountsRealUse`; `tests/browser/test_pages.py` `test_evolution_tells_waiting_drafts_and_missing_skills`, `test_a_bar_has_the_color_of_its_tone` | pass 2026-12-14 |
| **TST-DZ** | PRD-CW | The graph turns in space and does not take a drag for a click, counts its kinds, says of when the code is, lists what a point is linked to and the session it comes from, shows faded links on request, writes a name with a tag as text, and says when it is empty | `tests/browser/test_pages.py` `test_the_knowledge_graph_turns_and_names_what_a_point_is_linked_to`, `test_an_empty_graph_says_so` | pass 2026-12-14 |
| **TST-EA** | PRD-B, PRD-L | The session history sorts by length and by tool calls, lessons are narrowed by state, the heat map holds every prompt at its local hour, and a closed session leaves the Live page after ten minutes | `tests/browser/test_pages.py` `test_the_history_lists_sorts_and_opens_sessions`, `test_lessons_are_narrowed_by_their_state`, `test_the_heat_map_has_every_prompt_at_its_local_hour`, `test_a_closed_session_leaves_the_live_page_after_ten_minutes` | pass 2026-12-14 |
| **TST-EB** | PRD-CX | A mention of the command is no lookup. The answer is kept on import, found or nothing is told apart, and a file opened after it is counted. A script's lookups and idle time stay out. The tokens of a turn are the sum of its replies, and an OpenCode call is in the turn of its time. The page shows the questions without an answer, marks a project name that has no notes, and opens their session with what the graph holds. A prompt shows how long it was worked on | `tests/python/test_lookups.py`; `tests/python/test_auto_import.py` `test_the_answer_of_a_lookup_in_memory_is_kept`, `test_import_opencode_full_session`; `tests/python/test_dashboard_v2.py` `test_what_followed_a_lookup`, `test_a_prompt_says_how_long_it_was_worked_on`; `tests/browser/test_pages.py` `test_memory_shows_its_stages_and_finds_a_lesson` | pass 2026-12-14 |
| **TST-EC** | PRD-H, PRD-CI | What the status line hands over is kept without a word printed, whatever it is; the figures of the script come first; what is not given is no zero. A resumed session keeps the cost and lines of its earlier runs, and none is added twice. The row shows model, effort, context, cost, and lines, follows them without a reload, and fits its column; the history has the cost; a session without them shows none | `tests/python/test_status_line.py`; `tests/browser/test_pages.py` `test_a_row_shows_what_the_status_line_shows` | pass 2026-12-14 |
| **TST-ED** | PRD-I | A session that ends is summarised once, and again when it went on; not one a script ran, nor an empty one; a missing key only leaves a line; the chosen model is asked; a killed session gets its summary, but not one that runs, one whose process is not known, or an old one | `tests/python/test_outcome.py` `test_a_session_that_ends_gets_its_summary_once`, `test_no_summary_for_what_a_script_ran_or_nobody_wrote_in`, `test_without_a_key_the_end_of_a_session_only_says_so`, `test_the_chosen_model_is_asked`, `test_a_killed_session_gets_its_summary_when_another_ends`; `tests/hooks/on-session-end.bats` | pass 2026-12-14 |
| **TST-EE** | PRD-CD | A session whose turn has ended while a program it started still runs is waiting or ready when its reply says so, else working, and the row names the program; a running turn, a file of another session, and a file that cannot be read change nothing | `tests/python/test_dashboard_v2.py` `test_a_program_in_the_background_does_not_hide_that_the_session_waits`, `test_a_program_in_the_background_is_told_from_a_turn`; `tests/browser/test_pages.py` `test_a_session_that_asks_while_its_program_runs_stands_as_waiting` | pass 2026-12-14 |

Every function of the pages has a test (ARD-CH).

## Test Execution Order

Run `tests/analytics/test_hooks.py` first, because the page shows what the hooks record. Then run `tests/python/test_dashboard_v2.py`, `tests/python/test_spec_progress.py`, and `tests/python/test_web_site.py`. Then run `tests/browser`, which needs Playwright and Chromium: `pip install -e ".[test,browser-test]"` and `playwright install chromium`. TST-DJ runs before a release, with `COWORKER_CHECK_DB` set to a copy of the database. The cases done by hand come last, on a dashboard that runs the new code.

## Expected Pass Threshold

Every case must pass. TST-CE, TST-CP, and TST-CQ are done by hand: TST-CE with real sessions, TST-CP because the suite runs no skill, and TST-CQ because taste cannot be computed.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-CA | TST-CA, TST-CV |
| PRD-CB | TST-CB, TST-CX, TST-DK, TST-DU |
| PRD-CC | TST-CC |
| PRD-CD | TST-CD, TST-DK, TST-EE |
| PRD-CE | TST-CE, TST-CY |
| PRD-CF | TST-CF, TST-CZ, TST-DK, TST-DO |
| PRD-CG | TST-CG, TST-CZ |
| PRD-CH | TST-CH |
| PRD-CI | TST-CI, TST-CZ |
| PRD-CJ | TST-CJ, TST-CZ, TST-DW |
| PRD-CK | TST-CK, TST-CZ |
| PRD-CL | TST-CL, TST-CZ, TST-DA |
| PRD-CM | TST-CM, TST-CZ, TST-DA, TST-DK, TST-DN |
| PRD-CN | TST-CN, TST-CZ |
| PRD-CO | TST-CO, TST-DB, TST-DC, TST-DL, TST-DV |
| PRD-CP | TST-CP |
| PRD-CQ | TST-CQ, TST-DD |
| PRD-CR | TST-CR, TST-CT, TST-DR |
| PRD-CS | TST-CS, TST-DF |
| PRD-CT | TST-CT to TST-DJ |
| PRD-CU | TST-DM, TST-DN |
| PRD-CV | TST-DP, TST-DQ |
| PRD-CW | TST-DZ |
| PRD-CX | TST-EB |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with TST-CA to TST-CS |
| 0.2 | 2026-12-13 | TST-CT to TST-DL added; cases that only read the source text say so (ARD-CH) |
| 0.3 | 2026-12-14 | TST-DM to TST-DO added; TST-DA reworded (ARD-CJ) |
| 0.4 | 2026-12-14 | TST-DP and TST-DQ added (ARD-CK) |
| 0.5 | 2026-12-14 | TST-DR added (ARD-CL) |
| 0.6 | 2026-12-14 | TST-DV added; TST-CI follows DSGN-CG |
| 0.7 | 2026-12-14 | TST-DS added |
| 0.8 | 2026-12-14 | TST-DW added |
| 0.9 | 2026-12-14 | TST-DT added |
| 0.10 | 2026-12-14 | TST-DU added |
| 0.11 | 2026-12-14 | TST-DU covers the figures |
| 0.12 | 2026-12-14 | TST-DX added |
| 0.13 | 2026-12-14 | TST-DF and TST-DH extended |
| 0.14 | 2026-12-14 | TST-DY added |
| 0.15 | 2026-12-14 | TST-DZ and TST-EA added; no function is left without a test |
| 0.16 | 2026-12-14 | TST-DZ: the session of a point |
| 0.17 | 2026-12-14 | TST-DZ: the date of the code |
| 0.18 | 2026-12-14 | TST-EB added |
| 0.19 | 2026-12-14 | TST-EB: the tokens of a turn |
| 0.20 | 2026-12-14 | TST-EB: a project name without notes |
| 0.21 | 2026-12-14 | TST-DX: which summaries are counted |
| 0.22 | 2026-12-14 | TST-DX: one total of sessions |
| 0.23 | 2026-12-14 | TST-DF: the median time |
| 0.24 | 2026-12-14 | TST-DI: tokens by the model of each reply |
| 0.25 | 2026-12-14 | TST-EC and TST-ED added; TST-CK, TST-DM, and TST-DP follow ARD-CQ |
| 0.26 | 2026-12-14 | TST-EC: a resumed session |
| 0.27 | 2026-12-14 | TST-EE added |
