---
feature: walter-worker-swarm
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Test Plan

Cases for the requirements of the [PRD](../prd/walter-worker-swarm-prd.md) as designed in the [design](../design/walter-worker-swarm-design.md). A case is automated, a field test, or done by hand; the design's Testing Decisions explain the three. A field test starts real Claude Code sessions in a tmux server of its own and costs tokens.

## Test Cases

### Automated

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-B | With a catalog of two projects, one with two checkouts, the brief lists both projects, the three checkouts with their branches, each checkout's active feature and its unfinished lines | `tests/python/test_lead_brief.py::test_brief_lists_projects_checkouts_features` | pass 2026-12-25 |
| **TST-B** | PRD-B | A catalog entry whose folder is missing is listed with a remark, and the rest of the brief is printed | `tests/python/test_lead_brief.py::test_missing_project_does_not_stop_brief` | pass 2026-12-25 |
| **TST-C** | PRD-C | Sessions of different projects come out by last activity, newest first; one older than 10 days is left out, and comes back with `--days 30` and with `--all`. A session that runs now is listed although the database does not hold it yet, or holds it outside the window | `tests/python/test_lead_brief.py::test_sessions_recent_first_and_window`, `::test_a_running_session_is_listed_before_the_importer_has_stored_it` | pass 2026-12-25 |
| **TST-D** | PRD-D | A search that finds a note from 5 days ago returns it and names the 10-day period; one whose only match is 20 days old widens to 30 days and says so; results of two sessions come newest first | `tests/python/test_memory_search_window.py` | pass 2026-12-25 |
| **TST-E** | PRD-L | Importing a transcript whose lines carry a name and a team fills `team` and `agent_name`; a transcript without them leaves both empty | `tests/python/test_roster.py::test_import_fills_team_and_name` | pass 2026-12-25 |
| **TST-F** | PRD-L, PRD-N | The session whose id starts with the eight characters of a team's name is found as its lead, and the team's members are listed after the lead has ended | `tests/python/test_roster.py::test_lead_and_members` | pass 2026-12-25 |
| **TST-G** | PRD-G | `coworker lead folder` and `coworker upgrade` create the tech-lead folder under `projects_root` with its `CLAUDE.local.md` and leave the project catalog as it was; run again with a changed file in the folder, they change nothing; a dry run of the upgrade makes nothing. The same call inside `coworker self-install` has no automated case | `tests/python/test_tech_lead_folder.py` | pass 2026-12-25 |
| **TST-H** | PRD-I | Inside tmux the start command builds the Claude Code call with mode `auto` and both switches in `--settings`; outside tmux it stops with a message unless `--no-panes` is given | `tests/python/test_lead_start.py` | pass 2026-12-25 |
| **TST-I** | PRD-M | With two other sessions running in the same checkout and one in another, the facts the session-start hook asks for name the two and not the third; with none they add nothing. The case calls the facts with prepared data; that the hook passes its session id on is not tested | `tests/python/test_session_start_peers.py` | pass 2026-12-25 |
| **TST-J** | PRD-F, PRD-N | For an ended session the reopen command prints a command with the checkout's folder and the session's id, and starts no process. A session that runs now and a session of another tool are refused. A folder name with shell characters stays one argument | `tests/python/test_lead_reopen.py` | pass 2026-12-25 |
| **TST-K** | PRD-O | The Live data of a lead and two teammates carries the team and name of each teammate, the lead's session, and the lead mark, and all three name one project and checkout | `tests/python/test_live_teams.py::test_team_fields_and_grouping` | pass 2026-12-25 |
| **TST-L** | PRD-P | A teammate that has taken a task of the team's task list shows it in its Live data; one without a task shows none | `tests/python/test_live_teams.py::test_task_on_card` | pass 2026-12-25 |
| **TST-M** | PRD-Q | A feature with a final PRD, a draft design and no test plan is reported as exactly that | `tests/python/test_live_teams.py::test_document_stage` | pass 2026-12-25 |
| **TST-U** | PRD-O, PRD-P, PRD-Q | In a browser, a project holds one group per checkout; a team's cards stand together with the lead first, each with its mark and task; the tab's title counts the sessions that wait, and a card that starts to wait stays where it was; a feature's tile says the state of each document | `tests/browser/test_pages.py::test_a_project_holds_a_group_for_each_checkout`, `::test_a_team_stands_together_and_the_tab_counts_who_waits`, `::test_a_tile_says_the_state_of_its_document` | pass 2026-12-25 |
| **TST-V** | PRD-R | A folder that is no checkout is refused. A checkout is refused with each thing it lacks: the feature context, the feature's record, and the missing documents by name. In a folder of checkouts the command lists them with their feature and whether they are ready, starts in the one whose number is typed, refuses one that is not ready, and stops when nothing is typed | `tests/python/test_lead_start.py::test_a_folder_that_is_no_checkout_is_refused`, `::test_a_checkout_is_refused_with_each_thing_it_lacks`, `::test_in_a_folder_of_checkouts_it_asks_which_one_and_starts_there` | pass 2026-12-25 |

### Field tests and by hand

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-N** | PRD-E | A session in one folder sends an instruction by name to a lead in another folder; the lead asks its two teammates and the answer comes back | By hand: two sessions in two folders in a tmux server of their own, as in test run 3 | pass 2026-12-25 |
| **TST-O** | PRD-I | A lead started with the start command inside tmux gets its teammates as panes of its own window, no new tmux server appears, and a task file is written for each task | Field-test script (IMPL-I) | not run |
| **TST-P** | PRD-H | Both teammates report the marker words placed in the checkout's `CLAUDE.md` and `CLAUDE.local.md`, and the team's record shows one folder for all members | By hand, as in test run 3; later the field-test script | pass 2026-12-25 |
| **TST-Q** | PRD-J, PRD-K | Given a plan with three tasks, two of which change the same file, the lead names three teammates after the tasks, orders the two, runs the acceptance step after the last task, and asks its non-blocking questions once at the end | Field-test script, then reading the lead's transcript | not run |
| **TST-R** | PRD-N | A teammate that was shut down is resumed by its session id in a new pane and states the first task it was given | By hand, as in test runs 1 and 3 | pass 2026-12-25 |
| **TST-S** | PRD-O, PRD-P, PRD-Q | With a real lead and two teammates running, the Live page in a browser shows them grouped under their project and checkout with the lead first, and the browser console shows no error | By hand with Playwright | not run |

| **TST-T** | PRD-A, PRD-B | A session started in the tech-lead folder and asked one question ("what is everyone working on?") reads the brief before it answers, and its answer names every catalog project and every session that runs now; the session-start hook does not ask it to create a feature | By hand: `coworker lead folder`, then `claude -n tech-lead` in that folder; compare the answer with `coworker lead brief --json` | pass 2026-12-25 |

The three cases marked pass were run on 2026-12-25 against Claude Code 2.1.349 itself, before any code of this feature existed; the record is `../raw/research/2026-12-25-agent-teams-field-test.md`. They go back to not run when Claude Code's behavior or the case changes. TST-S was run in part on 2026-12-25: the page was opened with 8 real sessions, grouped by project and checkout, with no console error; no real team was running, so the team marks were seen in the automated cases only, and the case stays not run.

TST-T was run on 2026-12-25 with the installed tool: the session used the skill, read the brief, named all 14 projects and the 8 running sessions, and passed on one session's answer.

## Test Execution Order

The automated cases run first, in any order, with `pytest`. TST-S follows, because it needs the page built. The field cases TST-O, TST-P and TST-Q run last and once per release of this feature, after a Claude Code update, or when the start command changes.

## Expected Pass Threshold

Every automated case passes. Every field and by-hand case has been run and passes before the feature is called done; a field case that fails after a Claude Code update is a defect to report, not a case to drop.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-T |
| PRD-B | TST-A, TST-B, TST-T |
| PRD-C | TST-C |
| PRD-D | TST-D |
| PRD-E | TST-N |
| PRD-F | TST-J |
| PRD-G | TST-G |
| PRD-H | TST-P |
| PRD-I | TST-H, TST-O |
| PRD-J | TST-Q |
| PRD-K | TST-Q |
| PRD-L | TST-E, TST-F |
| PRD-M | TST-I |
| PRD-N | TST-F, TST-J, TST-R |
| PRD-O | TST-K, TST-U, TST-S |
| PRD-P | TST-L, TST-U, TST-S |
| PRD-Q | TST-M, TST-U, TST-S |
| PRD-R | TST-V |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | TST-A to TST-S |
| 0.2 | 2026-12-25 | Results of the automated cases TST-A to TST-M; TST-S run in part |
| 0.3 | 2026-12-25 | After the spec review: TST-T and TST-U added; TST-C, TST-G, TST-I, TST-J, TST-K say what their tests show; TST-N covers PRD-E only |
| 0.4 | 2026-12-25 | TST-T run by hand after the merge: pass |
| 0.5 | 2026-12-25 | TST-V: the start command checks the checkout |
