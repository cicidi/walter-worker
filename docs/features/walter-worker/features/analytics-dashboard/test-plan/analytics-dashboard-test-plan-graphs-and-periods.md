---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Analytics Dashboard — Test Plan: usage by period, and two graphs

This is a part of the [test plan](analytics-dashboard-test-plan.md). It tests the [design part](../design/analytics-dashboard-design-graphs-and-periods.md) and the [PRD part](../prd/analytics-dashboard-prd-graphs-and-periods.md).

**Identifiers go on from the part on session search,** which ends at TST-FQ.

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-FR** | PRD-DV | In a database with sessions 1, 2 and 40 days old and one prompt, one skill use and one MCP call of today in the session of 2 days ago: each of the four periods counts what happened in it; the session of 2 days ago counts today; "all time" agrees with the Overview's totals; the project filter narrows the figures and the time range does not; the route answers | `tests/python/test_dashboard_v2.py` `TestUsageByPeriod`: `test_each_period_counts_what_happened_in_it`, `test_all_time_agrees_with_the_overview`, `test_the_other_filters_narrow_it_and_the_time_range_does_not`, `test_the_page_can_ask_for_it` | pass 2026-12-25 |
| **TST-FS** | PRD-DW, PRD-DX | A dependency stated from both sides of the catalog is one edge, a project is not upstream of itself, and a name the catalog does not hold is marked; a catalog that cannot be read says so. The skill-order file gives its edges as YAML and as JSON, with and without the `rules` key, and names are compared without `/` and without the plugin; no file set, a file that is missing and a file that cannot be parsed each say so and give no edge, also a file that makes the parser fail in an unusual way; the edges are those the skill gate uses; both routes answer | `tests/python/test_dashboard_graphs.py`, all tests | pass 2026-12-25 |
| **TST-FT** | PRD-DV | In a real browser the Overview shows the four periods with the figures counted by hand from the test data; after a prompt of today is stored in a session 40 days old, today's row shows one active session and one prompt; the table stays the same when the time range is set to 7 days | `tests/browser/test_pages.py` `test_today_the_week_and_the_month_stand_side_by_side` | pass 2026-12-25 |
| **TST-FU** | PRD-DW, PRD-DX | In a real browser: with nothing recorded each page says what is missing and draws nothing. With a catalog and a skill-order file each graph is drawn with what comes first on the left, the figure or the note under each name, and one arrow for each edge; a project with no arrow is named under the drawing; skills that need each other in a circle are drawn from the left with a visible arrow back, and named; a file that cannot be parsed is said. An arrow that passes a column does not run through the box of a project it does not belong to, nor does one to the next column. A route that fails leaves the rest of its page | `tests/browser/test_pages.py` `test_the_skill_order_file_is_drawn_first_skill_on_the_left`, `test_the_projects_are_drawn_upstream_on_the_left`, `test_an_arrow_that_passes_a_column_runs_between_the_rows`, `test_an_arrow_to_the_next_column_does_not_cross_a_wider_box`, `test_a_part_that_fails_does_not_take_its_page_down`, `test_a_catalog_that_cannot_be_read_is_not_called_empty`, and `test_skills_come_first_then_mcp_then_tools` for the order of the sections | pass 2026-12-25 |
| **TST-FV** | PRD-DV to PRD-DX | On the owner's database and files, on a build of the branch: the figures of the table are compared with direct counts in the database and with the other pages | By hand, the steps below | pass 2026-12-25 |

**TST-FV, the steps and what was found on 2026-12-25.** The functions behind the three routes were called on the owner's machine against `~/.coworker/analytics/analytics.db`, `~/.coworker/project.yaml` and the owner's settings. The dashboard on that machine has a password, which was not used; the page itself was looked at in a real browser with the test data of TST-FT and TST-FU.

- With what a script ran counted too, the tool calls of today were 5,917 and of all time 93,282. A direct count in the table `tool_calls` gave the same two numbers.
- With what a script ran left out, as the pages show it, "all time" gave 4,621 prompts and 92,333 tool calls, the totals of the Overview; and 457 skill uses and 2,282 MCP calls, the sums of the page Tools and skills.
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
| PRD-DV | TST-FR, TST-FT, TST-FV |
| PRD-DW | TST-FS, TST-FU, TST-FV |
| PRD-DX | TST-FS, TST-FU, TST-FV |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with TST-FR to TST-FV, each run |
| 0.2 | 2026-12-25 | After review: the cases on failure, circles and widths; run again |
