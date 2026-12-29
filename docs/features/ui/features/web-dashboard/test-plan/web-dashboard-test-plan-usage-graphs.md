---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Web Dashboard — Test Plan: usage and graphs

This test plan holds the cases for the [PRD](../prd/web-dashboard-prd-usage-graphs.md), whose behavior is in the [design](../design/web-dashboard-design-usage-graphs.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. The [entry design](../design/web-dashboard-design.md#dsgn-dw) says which part holds which.

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-CS** | PRD-CS | A typed skill and a loaded one are added, a command that is not a skill is left out, and a resumed session's copy counts once | `tests/python/test_dashboard_v2.py` `test_a_skill_counts_when_it_is_typed_and_once_when_resumed` | pass 2026-12-13 |
| **TST-DF** | PRD-CS | Skills come first, then MCP servers, then the built-in tools, each with its counts; installed skills that were never used are named, and the time of a tool is the median of the calls that have one (`test_installed_skills_nobody_used_are_named`, `tests/python/test_dashboard_v2.py` `test_the_time_of_a_tool_is_the_median_of_the_calls_that_have_one`) | `tests/browser/test_pages.py` `test_skills_come_first_then_mcp_then_tools` | pass 2026-12-13 |
| **TST-DX** | PRD-B | A session counts as lost only when every attempt to capture it failed; the page lists the notes each active feature hands to a new session, says why there are none, and says when it is switched off. Only a summary that the session shows is counted. Every figure has the same total of sessions | `tests/python/test_dashboard_v2.py` `test_only_a_session_that_never_got_through_is_lost`, `test_the_notes_a_new_session_is_handed`, `test_a_summary_is_the_one_the_session_shows`, `test_every_figure_counts_the_same_sessions`; `tests/browser/test_pages.py` `test_memory_says_what_a_new_session_is_handed` | pass 2026-12-14 |
| **TST-DY** | PRD-B | Only sessions that used a skill an agent wrote count as reuse, a skill nobody used adds nothing to the score, a decided draft does not wait, an active skill that is not installed is named, and a bar has the color of its tone | `tests/python/test_dashboard.py` `TestEvolutionCountsRealUse`; `tests/browser/test_pages.py` `test_evolution_tells_waiting_drafts_and_missing_skills`, `test_a_bar_has_the_color_of_its_tone` | pass 2026-12-14 |
| **TST-DZ** | PRD-CW | The graph turns in space and does not take a drag for a click, counts its kinds, says when the code is from, lists what a point is linked to and the session it comes from, shows faded links on request, writes a name with a tag as text, and says when it is empty | `tests/browser/test_pages.py` `test_the_knowledge_graph_turns_and_names_what_a_point_is_linked_to`, `test_an_empty_graph_says_so` | pass 2026-12-14 |
| **TST-EB** | PRD-CX | A mention of the command is not a lookup. The answer is kept on import, an answer that found something is told apart from one that found nothing, and a file opened after it is counted. A script's lookups and idle time stay out. The tokens of a turn are the sum of its replies, and an OpenCode call is in the turn of its time. The page shows the questions without an answer, marks a project name that has no notes, and opens their session with what the graph holds. A prompt shows how long it was worked on | `tests/python/test_lookups.py`; `tests/python/test_auto_import.py` `test_the_answer_of_a_lookup_in_memory_is_kept`, `test_import_opencode_full_session`; `tests/python/test_dashboard_v2.py` `test_what_followed_a_lookup`, `test_a_prompt_says_how_long_it_was_worked_on`; `tests/browser/test_pages.py` `test_memory_shows_its_stages_and_finds_a_lesson` | pass 2026-12-14 |
| **TST-FI** | PRD-DM | A time falls in the right one of 13 rolling weeks, or none; each skill row has a wave of 13 points after Last used | `tests/python/test_dashboard_v2.py` `test_the_trend_of_a_skill_goes_by_week`, `tests/browser/test_pages.py` `test_each_skill_has_its_wave_of_the_last_three_months` | pass 2026-12-16 |
| **TST-FR** | PRD-DV | In a database with sessions 1, 2 and 40 days old and one prompt, one skill use and one MCP call of today in the session of 2 days ago: each of the four periods counts what happened in it; the session of 2 days ago counts today; "all time" agrees with the Overview's totals; the project filter narrows the figures and the time range does not; the route answers | `tests/python/test_dashboard_v2.py` `TestUsageByPeriod`: `test_each_period_counts_what_happened_in_it`, `test_all_time_agrees_with_the_overview`, `test_the_other_filters_narrow_it_and_the_time_range_does_not`, `test_the_page_can_ask_for_it` | pass 2026-12-25 |
| **TST-FS** | PRD-DW, PRD-DX | A dependency stated from both sides of the catalog is one edge, a project is not upstream of itself, and a name the catalog does not hold is marked; a catalog that cannot be read says so. The skill-order file gives its edges as YAML and as JSON, with and without the `rules` key, and names are compared without `/` and without the plugin; no file set, a file that is missing and a file that cannot be parsed each say so and give no edge, and so does a file that makes the parser fail in an unusual way; the edges are those the skill gate uses; both routes answer | `tests/python/test_dashboard_graphs.py`, all tests | pass 2026-12-25 |
| **TST-FT** | PRD-DV | In a real browser the Overview shows the four periods with the figures counted by hand from the test data; after a prompt of today is stored in a session 40 days old, today's row shows one active session and one prompt; the table stays the same when the time range is set to 7 days | `tests/browser/test_pages.py` `test_today_the_week_and_the_month_stand_side_by_side` | pass 2026-12-25 |
| **TST-FU** | PRD-DW, PRD-DX | In a real browser: with nothing recorded each page says what is missing and draws nothing. With a catalog and a skill-order file each graph is drawn with what comes first on the left, the figure or the note under each name, and one arrow for each edge; a project with no arrow is named under the drawing; skills that need each other in a circle are drawn from the left with a visible arrow back, and named; a file that cannot be parsed is reported. An arrow that passes a column does not run through the box of a project it does not belong to, nor does an arrow to the next column. A route that fails leaves the rest of its page in place | `tests/browser/test_pages.py` `test_the_skill_order_file_is_drawn_first_skill_on_the_left`, `test_the_projects_are_drawn_upstream_on_the_left`, `test_an_arrow_that_passes_a_column_runs_between_the_rows`, `test_an_arrow_to_the_next_column_does_not_cross_a_wider_box`, `test_a_part_that_fails_does_not_take_its_page_down`, `test_a_catalog_that_cannot_be_read_is_not_called_empty`, and `test_skills_come_first_then_mcp_then_tools` for the order of the sections | pass 2026-12-25 |
| **TST-HS** | PRD-GM | With notes in a made-up home folder: the endpoint gives each with project, type, file, text and the local date, 20:00 behind UTC too; a question gives the notes that `ww memory search` gives; kind, project and "Only mine" narrow them. A foreign name and a missing password are refused. In a real browser the page lists, narrows and opens them, also without the vector store; a note with HTML in its name, text and file name is shown as text; the date does not move with the browser's time zone; the lessons are listed when the notes fail; a long note is cut, a link out of the memory folders is not followed, a damaged note costs only itself, and a request reads each note once; a question without an answer names the notes that fit. The terminal page lists them too | `tests/python/test_dashboard_v2.py` `TestClaudesOwnNotes`; `tests/browser/test_pages.py` and `tests/tui/test_tui.py`, the tests with `claudes_own_notes` in their name | pass 2026-12-28 |
| **TST-FV** | PRD-DV to PRD-DX | On the owner's database and files, on a build of the branch: the figures of the table are compared with direct counts in the database and with the other pages | By hand, the steps below | pass 2026-12-25 |

**TST-FV, the steps and what was found on 2026-12-25.** The functions behind the three routes were called on the owner's machine against `~/.coworker/analytics/analytics.db`, `~/.coworker/project.yaml` and the owner's settings. The dashboard on that machine has a password, which was not used; the page itself was looked at in a real browser with the test data of TST-FT and TST-FU.

- When what a script ran is counted too, the tool calls were 5,917 for today and 93,282 for all time. A direct count in the table `tool_calls` gave the same two numbers.
- When what a script ran is left out, as the pages show it, "all time" gave 4,621 prompts and 92,333 tool calls, the totals of the Overview. It also gave 457 skill uses and 2,282 MCP calls, the sums of the page Tools and skills.
- Today and 7 days gave the same figures. The database holds no tool call between 2026-12-18 and 2026-12-24, so this is what the data says.
- The answer took 0.35 seconds.
- The catalog held 14 projects and no upstream or downstream line, and no skill-order file was set, so both pages show their sentence and no drawing.

## Test Execution Order

The automated cases run with the rest: `python -m pytest tests/python tests/browser`. TST-FV runs last, on the branch before the merge.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-CS | TST-CS, TST-DF |
| PRD-CW | TST-DZ |
| PRD-CX | TST-EB |
| PRD-DM | TST-FI |
| PRD-DV | TST-FR, TST-FT, TST-FV |
| PRD-DW | TST-FS, TST-FU, TST-FV |
| PRD-DX | TST-FS, TST-FU, TST-FV |
| PRD-FG | TST-CS, TST-HF |
| PRD-FH | TST-DF |
| PRD-FI | TST-DF |
| PRD-FJ | TST-DY |
| PRD-FK | TST-DY |
| PRD-FL | TST-DZ |
| PRD-FM | TST-DI |
| PRD-FO | TST-DX |
| PRD-FP | TST-DX |
| PRD-GM | TST-HS |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with TST-FR to TST-FV, each run |
| 0.2 | 2026-12-25 | After review: the cases on failure, circles and widths; run again |
| 0.3 | 2026-12-26 | Moved from a part of the analytics-dashboard test plan (ARD-DO); the cases for PRD-CS, PRD-CW, PRD-CX, PRD-DM and two for PRD-B came from the parts on live sessions and live answers |
| 0.4 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.5 | 2026-12-26 | Traceability of PRD-FG to PRD-FM, PRD-FO, PRD-FP |
| 0.6 | 2026-12-26 | PRD-FG: TST-HF |
| 0.6.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.0 | 2026-12-28 | TST-HS added (cicidi/walter-worker#291) |
| 0.7.1 | 2026-12-28 | TST-HS passes |
| 0.7.2 | 2026-12-28 | TST-HS: damaged and long notes, links, a request that fails, each note read once |
