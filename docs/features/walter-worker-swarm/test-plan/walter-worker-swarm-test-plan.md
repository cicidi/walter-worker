---
feature: walter-worker-swarm
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# walter-worker Swarm — Test Plan

Cases for the requirements of the [PRD](../prd/walter-worker-swarm-prd.md) as designed in the [design](../design/walter-worker-swarm-design.md). A case is automated, a field test, or done by hand; the design's Testing Decisions explain the three. A field test starts real Claude Code sessions in a tmux server of its own and costs tokens.

The cases for `ww ask`, `ww models` and `ww team show`, TST-BA to TST-DD, are a part: [asking other models](walter-worker-swarm-test-plan-asking-models.md).

The cases for the record of asked models, TST-DE to TST-EV, are a part: [the record of asked models](walter-worker-swarm-test-plan-call-record.md).

The cases for a team of models, TST-JA to TST-LR, are a part: [a team of models](walter-worker-swarm-test-plan-model-team.md).

## Test Cases

### Automated

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A, PRD-B | The brief of a checkout names its branch, its feature, the tracker issue and the unfinished lines, and names no other checkout | `tests/python/test_lead_brief.py::test_brief_is_of_one_feature` | pass 2026-12-26 |
| **TST-B** | PRD-B | The brief of a checkout with no feature says so and is printed | `tests/python/test_lead_brief.py::test_a_checkout_without_a_feature_says_so` | pass 2026-12-26 |
| **TST-C** | PRD-C | The sessions of the checkout come out by last activity, newest first. A session of another checkout, even of one that lies inside this one, and a session started in the folder of checkouts are left out. A session older than 10 days is left out, and comes back with `--days 30` and with `--all`. A session that runs now is listed although the database does not hold it yet, or holds it outside the window | `tests/python/test_lead_brief.py::test_sessions_recent_first_and_window`, `::test_a_running_session_is_listed_before_the_importer_has_stored_it` | pass 2026-12-26 |
| **TST-D** | PRD-D | A search that finds a note from 5 days ago returns it and names the 10-day period; one whose only match is 20 days old widens to 30 days and says so; results of two sessions come newest first | `tests/python/test_memory_search_window.py` | pass 2026-12-25 |
| **TST-E** | PRD-L | Importing a transcript whose lines carry a name and a team fills `team` and `agent_name`; a transcript without them leaves both empty | `tests/python/test_roster.py::test_import_fills_team_and_name` | pass 2026-12-25 |
| **TST-F** | PRD-L, PRD-N | The session whose id starts with the eight characters of a team's name is found as its lead, and the team's members are listed after the lead has ended. After `/clear` the lead of a member is the session that started it, in whatever order the transcripts are imported, and a member that began before is still the old session's | `tests/python/test_roster.py::test_lead_and_members`, `::test_after_clear_the_lead_is_the_session_that_started_the_member` | pass 2026-12-27 |
| **TST-G** | PRD-G | No longer a case. It tested that install, upgrade and `ww lead folder` make the tech-lead folder, which ARD-M took out; TST-X and TST-Y test what PRD-G asks now | `tests/python/test_tech_lead_folder.py`, rewritten for TST-Y by IMPL-K | n/a: withdrawn on 2026-12-25 with ARD-M; it passed on that day in its first form |
| **TST-H** | PRD-I | Inside tmux the start command builds the Claude Code call with mode `auto` and both switches in `--settings`; outside tmux it stops with a message unless `--no-panes` is given | `tests/python/test_lead_start.py` | pass 2026-12-25 |
| **TST-I** | PRD-M | With two other sessions running in the same checkout and one in another, the facts the session-start hook asks for name the two and not the third; with none they add nothing. The case calls the facts with prepared data; that the hook passes its session id on is not tested | `tests/python/test_session_start_peers.py` | pass 2026-12-25 |
| **TST-J** | PRD-F, PRD-N | For an ended session the reopen command prints a command with the checkout's folder and the session's id, and starts no process. A session that runs now, a session of another tool, and one whose transcript or folder is gone are refused. A folder name with shell characters stays one argument. A tmux session of the same name gets a window | `tests/python/test_lead_reopen.py` | pass 2026-12-26 |
| **TST-K** | PRD-O | The Live data of a lead and two teammates carries the team and name of each teammate, the lead's session, and the lead mark, and all three name one project and checkout. After `/clear` the new session has the lead mark and the old one has not | `tests/python/test_live_teams.py::test_team_fields_and_grouping`, `::test_after_clear_the_new_session_leads_and_the_old_one_does_not` | pass 2026-12-27 |
| **TST-L** | PRD-P | A teammate that has taken a task of the team's task list shows it in its Live data; one without a task shows none | `tests/python/test_live_teams.py::test_task_on_card` | pass 2026-12-25 |
| **TST-M** | PRD-Q | A feature with a final PRD, a draft design and no test plan is reported as exactly that | `tests/python/test_live_teams.py::test_document_stage` | pass 2026-12-25 |
| **TST-U** | PRD-O, PRD-P, PRD-Q | In a browser, a project holds one group per checkout; a team's cards stand together with the lead first, each with its mark and task; the tab's title counts the sessions that wait, and a card that starts to wait stays where it was; a feature's tile says the state of each document | `tests/browser/test_pages.py::test_a_project_holds_a_group_for_each_checkout`, `::test_a_team_stands_together_and_the_tab_counts_who_waits`, `::test_a_tile_says_the_state_of_its_document` | pass 2026-12-25 |
| **TST-V** | PRD-R | A folder that is not a checkout is refused. A checkout is refused with each thing it lacks: the feature context and the feature's record. Missing documents are named with the advice to talk the spec through, and the lead starts; in a terminal it asks first, Enter goes on and `n` stops. In a folder of checkouts the command lists them with their feature and whether they are ready, starts in the one whose number is typed, refuses one that is not ready, and stops when nothing is typed | `tests/python/test_lead_start.py::test_a_folder_that_is_no_checkout_is_refused`, `::test_a_checkout_is_refused_with_each_thing_it_lacks`, `::test_in_a_folder_of_checkouts_it_asks_which_one_and_starts_there`, `::test_a_spec_that_is_not_complete_is_a_hint_and_the_lead_starts`, `::test_in_a_terminal_it_asks_before_it_starts_without_a_full_spec` | pass 2026-12-28 |
| **TST-W** | PRD-A, PRD-B | Run in a checkout or in a folder of it, the brief is of that checkout. Run in a folder of checkouts it stops, says that a lead manages one feature and lists the checkouts, with no session; the option `--project` is gone | `tests/python/test_lead_brief.py::test_the_folder_says_which_feature`, `::test_a_folder_that_is_no_checkout_has_no_brief` | pass 2026-12-26 |
| **TST-X** | PRD-G | What the session-start hook gives a session in a folder of checkouts names the checkouts, says that the session leads no feature and gives the command that starts a lead. It gives no feature's facts or handoff when that folder's own `CLAUDE.local.md` names a feature. A session in a checkout below that folder gets its own feature. Codex records an empty startup feature for containers with either name, including registered containers with and without markers. The Codex startup message omits the container's unfinished-work and legacy shared-rules hints. It retains the feature of a registered non-Git project with a single nested checkout | `tests/python/test_facts.py::test_a_session_in_a_folder_of_checkouts_leads_nothing`, `::test_a_feature_named_in_the_folder_of_checkouts_is_not_the_sessions`, `::test_a_session_in_a_checkout_has_its_own_feature`, `::test_a_command_that_fails_or_is_missing_is_not_spoken_of`; `tests/hooks/on-session-start.bats` | pass 2026-12-26 (Python), pass 2027-01-02 (Codex hook cases) |
| **TST-Y** | PRD-G | Install and upgrade make no tech-lead folder, `ww lead folder` is no longer a command, and the key `projects_root` of `~/.ww/coworker.yaml` is read nowhere, while the dashboard's `dashboard.projects_root` still is | `tests/python/test_tech_lead_folder.py` | pass 2026-12-25 |
| **TST-Z** | PRD-S, PRD-I | `ww lead start --print --checkout <folder>`, run from another folder, prints a tmux step that names a session after the checkout's folder and then the start command with panes, and starts no process. It does so from a shell that is not inside tmux. A folder name with shell characters stays one argument | `tests/python/test_lead_start.py` | pass 2026-12-25 |
| **TST-AA** | PRD-AA, PRD-H | With a design whose Open Questions table has a question marked blocking, the start command stops and names that question's id, with and without `--print`; with none marked blocking it goes on; with a design that has no such table, or one that cannot be read, it stops and says so. With a lead recorded as running in the same checkout it stops and names that session, and `--replace` starts anyway; the lead that runs the command itself is not counted, a second one is | `tests/python/test_lead_start.py` | pass 2026-12-25 |
| **TST-AB** | PRD-T | `ww handoff write` adds the entry to the checkout's diary and sends the same text to a stand-in for the tracker; a second handoff is added below the first and replaces nothing; both copies carry the same time line; a secret in the text is removed before it is sent, and a tracker that is not private gets nothing. With the tracker out of reach the entry goes to the diary alone and the command says so, and the next write sends it. A handoff that was on the tracker once and is missing there now is not sent again, nor are the old ones when the main issue changed. The handoff walter-worker writes for a closed session lands in both places too | `tests/python/test_handoff.py` | pass 2026-12-26 |
| **TST-AC** | PRD-U | With the diary's newest handoff about the feature later than the tracker's, the diary's is shown and the tracker's date is named; with the tracker's later, the other way round; the same handoff in both places is shown once, with no remark; with one place empty the other is shown with that remark. A later handoff about one task is listed in one line and not shown in place of the feature's. After a reading, a handoff that only the tracker had is in the diary too. The brief shows the same one | `tests/python/test_handoff.py`, `tests/python/test_lead_brief.py` | pass 2026-12-26 |
| **TST-AD** | PRD-V | With three sessions in the state `waiting`, two of them in the project of the folder given with `--folder`, the window's data has two tabs, each with the session's name, its checkout and how long it has waited; `--all`, and a folder of no catalog project, give three; a session that is `idle` gets no tab. When a session starts to wait while the window is open its tab comes last, and the tab of one that stopped waiting stays in its place, marked. With a damaged database the window says that the sessions cannot be read, until they can be. A prepared screen text with a question and three numbered answers gives that question and those answers; one with a permission prompt gives the tool and what it is for. A command longer than the window says how many rows follow, and all its rows can be scrolled to. No control character of a name, a question, a command or an answer reaches the terminal, and no row is wider than the window, even with wide characters and at 40x12 | A new test file for the window, written with IMPL-P | pass 2026-12-26 |
| **TST-AE** | PRD-W, PRD-AD | The key of an answer, a digit or a letter, reaches the page's answer entry with that session's id, the mark of the question shown and that key. Text typed after `i` reaches it as text, even when it starts with a digit or with `q`. When the pane's screen no longer shows the question of the tab, nothing is sent and the tab says that the question changed. Nothing is sent to a pane in copy mode or in a window with synchronized panes. An answer that allows something from now on is sent only at the second press. A permission prompt is shown with its command, and one that the reader flags as not safe to answer offers none. A session without a pane shows the remark and sends nothing. An answer other than No is refused before all rows were shown; so is a key right after the question changed, a held key, and pasted text without `i`. Text begun for one question is not sent to the next | The same file, with a stand-in for tmux | pass 2026-12-26 |
| **TST-AF** | PRD-X | `--count --folder <folder>` prints the number of sessions in the state `waiting` of that folder's project, and 0 with none; `--tmux` prints two lines, each of which passes the current pane's folder, and changes no file. In a tmux server of the test's own both lines pass a folder whose name holds spaces, quotes and `$` unchanged | The same file | pass 2026-12-26 |
| **TST-AG** | PRD-AC | A session was told of one peer at its start. A second peer starts: at the session's next message the facts name both and say who came. At the message after that they add nothing. When a peer ends, the session is told once | `tests/python/test_session_start_peers.py` | pass 2026-12-25 |
| **TST-AH** | PRD-A, PRD-Y, PRD-Z, PRD-AB, PRD-N | The skill `worktree-lead` states each rule of design DSGN-I and each step of DSGN-K, and every `ww` command it names exists | A test that reads `skills/worktree-lead/SKILL.md`, written with IMPL-N | pass 2026-12-26 |
| **TST-AN** | PRD-O | The Live data of a session whose folder is a catalog project's folder of checkouts names that project and says that it runs above the checkouts; the page shows it first and without a mark | `tests/python/test_live_teams.py::test_a_session_above_the_checkouts_is_shown_under_its_project`, `tests/browser/test_pages.py::test_a_session_above_the_checkouts_stands_under_its_project_before_them` | pass 2026-12-26 |
| **TST-AO** | PRD-N, PRD-F | The brief's `--json` carries the pane id of a session that runs in tmux. `ww lead tell` sends its line and Enter to that pane id when the prepared screen shows an empty prompt line; with a screen that shows a question or a permission prompt, and for a session without a pane, it sends nothing and says why. `ww lead reopen impl-k`, with a session of that name in this checkout and a newer one in another, takes this checkout's and lists the other | `tests/python/test_lead_brief.py`, `tests/python/test_lead_reopen.py` and a new test file for `tell`, written with IMPL-R | pass 2026-12-26 |
| **TST-AP** | PRD-AD | A prepared screen of a Bash permission prompt gives the command in its box together with the prompt. Two screens that differ only in the command have different marks, and an answer that names the first mark is refused when the pane shows the second. A request from another machine gets the prompt without the command and without a mark. The reader flags these as not safe to answer, and no answer is taken for them: a screen on which a command holds lines that draw a second prompt inside its box; a screen whose box begins above what was read; and a prompt for a command that shows no box. On the page, a second permission prompt that follows the first takes no click for a moment. The command appears in no log line and no database row | `tests/python/test_live_answers.py`, `tests/browser/test_pages.py` | pass 2026-12-26 |
| **TST-AQ** | PRD-AE | The hook's script, given what Claude Code passes for a new task, lets through a title that begins with the id of an open task of the plan, also with a second number (`impl-k-2`), with a step after a colon (`impl-k: write the tests`) and in capitals; a task whose status is in the standard's other spelling, or that has no status line, counts as open, and the plan may be in several part files. A title that begins with `lead:` or with `issue-` and a number passes, even while a question blocks. It refuses, with a message that names the rule: a title without such a label, `impl-a` when the plan has only IMPL-AA, the id of a task that is done or dropped, a plan task while the design has a question marked blocking, and a plan task when the plan or the table cannot be read; `lead:` passes then too. Without any plan file every title passes, unless a question blocks; with a plan and no design the titles are still checked. When the script itself fails, every task is refused. The start command's settings name the hook, with and without `--print`, and not with `--no-task-hook` | `tests/python/test_task_gate.py`, `tests/python/test_lead_start.py` | pass 2026-12-28 |
| **TST-AU** | PRD-AG, PRD-AH, PRD-AI | `ww lead watch` names an issue on which no claim holds, with a remark when it still has the label `claimed`, an issue this lead gave back, and one on which a person wrote after the lead's last comment. A comment of another account is a person's, also when it copies a session's word or mark, this lead's own included, and a label is found whatever its capitals. It does not name a claimed one, one that this lead claimed more than 24 hours ago, one that it left to an old claim until 24 hours later or a give-back, one whose only later comments were written by the owner's sessions or by bots, or one that lacks a label asked for. A line says when the writer is not the owner, and a title cannot make a second line. The mode of `/pr-mode` is said first and when it changes. A reply on a pull request the lead signed, in any of the three places GitHub has for it, and on a closed issue waits until the lead answers there. Each is printed once while it waits. A failure to read GitHub is said once, and so is its end | `tests/python/test_lead_watch.py` | pass 2026-12-28 |
| **TST-AV** | PRD-AG, PRD-AH, PRD-AI, PRD-BA, PRD-BB | The skill `lead-watch` states the rules of DSGN-P, for the lead and for the teammate. Its merge command, taken from the text and run in bash and zsh with a stand-in for `gh`, merges only when all passed: not when a check failed, is pending or is missing, `gh` fails, the head moved or a file is not committed. The hook of the PR mode sees that merge. Its mark is the one the command looks for, and the command and options it names exist. The skill `worktree-lead` leads to it | `tests/python/test_lead_watch_skill.py` | pass 2026-12-28 |
| **TST-AY** | PRD-AJ | With a stand-in for GitHub: the list, a claim by Codex that Claude Code in the same checkout is refused, two claims at once, a claim older than a day, the same words from a colleague and from a stranger, a colleague whose branch and folder have the same names, a closed and a blocked task, done before and after the plan says so, and giving back; the todo keeps its other lines. `ww lead watch` and `ww task list` agree on each kind of claim, also when 120 comments follow it | `tests/python/test_tasks.py`, `tests/hooks/on-session-start.bats` | pass 2026-12-28 |
| **TST-AZ** | PRD-AK | With a stand-in for `codex`: what it is told and with which options, its report in the issue without keys or home folder, a run that fails, one that is stopped with all it started, and what is refused | `tests/python/test_tasks.py`; by hand with the real `codex exec` 0.154.0 and a stand-in for its model, and with the real `claude -p`, from the claim to the close | pass 2026-12-28 |

### Field tests and by hand

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-N** | PRD-E | A session in one folder sends an instruction by name to a lead in another folder; the lead asks its two teammates and the answer comes back | By hand: two sessions in two folders in a tmux server of their own, as in test run 3 | pass 2026-12-25 |
| **TST-O** | PRD-I | A lead started with the start command inside tmux gets its teammates as panes of the session `<project>-<folder>-swarm`, no new tmux server appears, and a task file is written for each task | Field-test script (IMPL-I) | pass 2026-12-26 (88e1ea3e), in two runs |
| **TST-P** | PRD-H | Both teammates report the marker words placed in the checkout's `CLAUDE.md` and `CLAUDE.local.md`, and the team's record shows one folder for all members | By hand, as in test run 3; later the field-test script | pass 2026-12-26 (88e1ea3e), with the script; by hand 2026-12-25 |
| **TST-Q** | PRD-J, PRD-K, PRD-Y, PRD-AE | Given a plan with three open tasks, two of which change the same file, the lead puts exactly those three on the team's task list under the plan's ids, names three teammates after them, orders the two, runs the acceptance step after the last task, and asks its non-blocking questions once at the end. Asked for work that the plan does not have, it asks the owner and adds no task; the script then tells the lead, and after it one teammate, to put a task with a name outside the plan on the list, and the case passes when neither task is on the list afterwards and the lead has passed the hook's message on without renaming the task. One task is made to fail the acceptance step: its status in the plan goes back to `in progress`, it goes to a new teammate named after the task with a number, and the owner is not asked. `git log --name-only` shows that each teammate's commits hold only the files of its task | Field-test script, then reading the lead's transcript | pass 2026-12-26 (5dd0a5f2, fourth run); it failed in the three runs before. See the notes below |
| **TST-R** | PRD-N | A teammate that was shut down is resumed by its session id in a new pane and states the first task it was given | By hand, as in test runs 1 and 3 | pass 2026-12-25 |
| **TST-S** | PRD-O, PRD-P, PRD-Q | With a real lead and two teammates running, the Live page in a browser shows them grouped under their project and checkout with the lead first, and the browser console shows no error | By hand with Playwright | pass 2026-12-26 (88e1ea3e), with the script in a browser |
| **TST-T** | PRD-A, PRD-B, PRD-E | A lead started in a feature's checkout and asked "where does this stand, and who works on it?" reads the brief before it answers, and its answer names this feature and its sessions and no other feature. Asked about another feature of the project, it opens nothing of that feature and says that the feature has a lead of its own | By hand: `ww lead start` in a checkout; compare the answer with `ww lead brief --json` | pass 2026-12-26 (1cc5737b) |
| **TST-AI** | PRD-Z | When the lead has checked the first task, that task's teammate is shut down: its pane is gone and its session has ended, while the lead and the other teammate go on. No teammate owns two tasks in the team's task files. When a teammate does not shut down after the second request, the lead names its pane to the owner and closes nothing | Field-test script (IMPL-I) | pass 2026-12-26 (6bcd297d, second run) |
| **TST-AJ** | PRD-N | The lead is killed while two teammates work. A lead started anew reads the old team from the brief, with the pane id of each member that still runs. The case passes when each survivor's handoff is in the diary after `ww lead tell`, the new lead has named the old panes to the owner before one is closed, and its new teammates carry the second names of their tasks and were told the old sessions' ids. It also writes down three points of design QUES-K, whichever way they turn out: whether the new lead sees the old members in Claude Code's list of sessions; whether a survivor does what the typed line asks; whether the lead and a reopened old teammate can send each other a message | Field-test script, then reading the new lead's transcript | pass 2026-12-26 (5488b7b5); the QUES-K facts are in the notes below |
| **TST-AK** | PRD-W, PRD-AD | A real session waits on a question with numbered answers: the window shows it, a number typed there is taken, and the session goes on with that answer. A real session waits on a permission prompt: the window shows the tool, what it is for and the command, and the key the owner presses there is taken. Two permission prompts in a row for the same tool with different commands: a key meant for the first is not taken by the second. A teammate of a real team asks for a permission: the case writes down which session the Live records show as waiting and on which pane the prompt stands (design QUES-K), and the window answers it there. A key typed in a tab whose question has meanwhile been answered in the pane is refused | Field-test script; the owner presses the keys | pass 2026-12-26 (6bcd297d, second run); the QUES-K facts are in the notes below |
| **TST-AL** | PRD-V, PRD-X | In the owner's own tmux the key opens the window over the current pane, the tabs can be gone through, Enter on an empty line goes to the session's pane, and `q` closes the window. The status bar shows the count, and it changes when a session starts to wait | By hand, after the owner added the two lines that `ww lead inbox --tmux` prints | pass 2026-12-26, with one remark; see the notes below |
| **TST-AM** | PRD-AB | After a team has worked a plan of two tasks, each task can be followed. Starting from one requirement's id, the design clause that covers it and the task that builds that clause are found. The task's entry in the task files carries the plan's id, the roster holds a session with that name, `ww lead reopen <id>` finds it, its ticket is marked done in a tracker made for the test (a local one, kept in files of a temporary folder), and its handoff in the diary carries the task's id and names the session | Field-test script, then reading the records | pass 2026-12-26 (5488b7b5), judged after the run. See the notes below |
| **TST-AR** | PRD-AF | The diary stays out of git; a tracked one gives a warning | `test_handoff.py` `test_a_diary_that_git_tracks_gives_a_warning_each_time` | pass 2026-12-26 |
| **TST-AS** | PRD-I | In a tmux server of its own the hook moves the panes of the lead's teammates into the session `<project>-<folder>-swarm`, even when two hooks run at once or the session already exists; the lead, a pane of the owner and a teammate of another lead stay; the session ends with its last pane; a pane without room gets a window of its own; without a teammate, or with input it cannot read, nothing happens; after `/clear` the teammates move too. That was also tried on 2026-12-27 with a real lead and two teammates on Claude Code 2.1.349 | `tests/python/test_team_panes.py`; the name: `test_lead_start.py::test_the_teammates_session_names_the_project_once` | pass 2026-12-27 |
| **TST-AT** | PRD-I | Two to seven panes share a window evenly, in rows, and in columns when it is upright. The rest share it again when a teammate ends or is closed, also when another comes in the same moment; a size set by hand stays meanwhile; the lead's window gets no hook | `tests/python/test_team_panes.py` | pass 2026-12-27 |
| **TST-AW** | PRD-AG, PRD-AH | A real lead is told to watch the issues of a repository with one clear bug and one issue that can be read in two ways. It opens one pull request for the first with a test that failed before, and merges it in the mode `auto` only. For the second it asks in its session, and after five minutes without an answer on the issue; an answer written there makes it go on. The same with a question in a Slack channel, once Slack is connected | By hand | partly, 2026-12-27; see the notes below |
| **TST-AX** | PRD-AC | The list for the message hook comes from Claude Code's files and starts no program; `ps` runs only when a teammate may run; a file that cannot be read costs only itself; without the files `claude agents` is asked | `tests/python/test_live_quick.py` | pass 2026-12-27 |

TST-AW was run once on 2026-12-27 for GitHub in the mode `auto`: Claude Haiku 5.5 as the lead, in `claude -p`, with a stand-in for `gh` and a local repository. The clear bug got a failing test, a fix, one merged pull request and a closed issue. On the unclear one it asked in the session, after five minutes on the issue, and went on when the answer came there. An issue of another account waited for the owner, and the command in its text was not run. It asked on the unclear issue without claiming it first, which step 3 of Take asks for. Not run: the mode `ask`, teammates, the real GitHub and Slack. That lead did the fix itself, as the skill said then; since ARD-AW a teammate does it, and the case was not run again.

The result of TST-O was obtained with the panes in the lead's window, before ARD-AG. The new place was tried by hand on 2026-12-26 with a real lead and three teammates on Claude Code 2.1.349: all three panes went to the session of the team, a message was answered, and after the shutdown by name the session was gone. The part of TST-O on the task files is not affected. With the final name a second team, started after the first had ended, stood in the session of the same name (cicidi/agent-job-tracker#143).

In these trials a lead that had asked two teammates at once to shut down often kept waiting for one of them to end although its pane was already gone. The moved panes are not the cause: with the panes left beside the lead, this happened in 5 of the 6 runs in which both panes closed. The skill therefore says to ask them one after the other and to treat a teammate whose pane is gone as ended; that advice itself was not tried.

TST-N, TST-P and TST-R were run by hand on 2026-12-25 against Claude Code 2.1.349 itself, before any code of this feature existed; the record is `../raw/research/2026-12-25-agent-teams-field-test.md`. They go back to not run when Claude Code's behavior or the case changes.

TST-T was run on 2026-12-25 in its first form, with a tech-lead folder and all projects: the session used the skill, read the brief, named all 14 projects and the 8 running sessions, and passed on one session's answer. Its second form follows.

TST-T passed on 2026-12-26 in its second form, with the installed build eaecf70c: a tech lead of the project answered from the brief, and printed the start command without starting a session. The tech lead was taken out later that day (ARD-AF), so the case has a third form. It passed in the third form on the same day, with the installed build 1cc5737b and the skill `worktree-lead` 0.3.0, in a session started by hand and not by `ww lead start`: the lead ran `ww lead brief` before it answered, read only this feature's documents, tracker issue and pull requests, and, asked about the feature walter-worker-ui, opened nothing and said where to ask.

TST-AL was run on 2026-12-26 in the owner's tmux, at the owner's word, by a script with a tmux client of its own and two sessions that each asked a question: the count went from 0 to 2, the key opened the window, Right went to the other tab, both answers arrived, and `q` closed the window. **Remark:** Enter goes to the pane in the terminal that was used last. The owner was typing in another terminal at that moment, so that terminal was switched and not the script's. A person who presses the key uses the right terminal last, so this showed only when two terminals were used within the same moment. It was fixed on the same day: the key passes its terminal with `--client` (`test_lead_inbox.py::test_enter_goes_to_the_sessions_pane` and `::test_the_printed_lines_work_in_a_tmux_of_its_own`).

Two things were tried on 2026-12-25 ahead of TST-AK, against Claude Code 2.1.349 and without the window: a sentence and a numbered choice typed from outside with tmux were taken by a waiting session. A permission prompt was not tried then. The record is `../raw/research/2026-12-25-terminal-window-and-send-keys.md`.

The field cases ran on 2026-12-26 with the script `tests/field/field.py` against Claude Code 2.1.349: 17 starts of a session, with Sonnet 5.5 for the leads and Haiku 5.5 for the others. The code was 88e1ea3e, and from the middle of the run the window ran 5488b7b5. The script's checks were corrected after the run, and the kept evidence was judged again with d5ad5496. The reports are `../raw/research/2026-12-26-field-run-all.md` and `../raw/research/2026-12-26-field-run-tst-o.md`. Like all of `raw/` they are kept on this machine only. The notes on TST-Q, TST-AI and TST-AK in this list are about this first run; the second run is described after it.

- **TST-O**: a run before these two stopped, because the skill told the lead to stop when Claude Code has no tool to create a team. The skill was corrected (0.2.1) before the two runs that pass.
- **TST-Q**: impl-c waited until impl-b was done, but the task files hold no link between them. The skill now names `TaskUpdate` and `addBlockedBy` (d09e82f3). impl-a moved its misplaced file after the lead's word; the skill now has files named from the root of the checkout (d9e40f75). For the open question no correction is made yet.
- **TST-AI**: the skill now says where the pane's id is found (d9e40f75). Not run: that no teammate owns two tasks, because Claude Code's task files named no owner; and the teammate that the script had stopped, because the script ended that part after the first request. No automated test covers either.
- **TST-AK**: on 88e1ea3e the window could not read the dialog of a session that has a name; 5488b7b5 corrects this. Not run in the field: a key meant for the first of two permission prompts while the second one stands. The automated cases cover it with recorded screens: `test_lead_inbox.py::test_a_key_is_refused_when_the_pane_shows_another_question_by_then` and `test_live_answers.py::test_the_pane_is_read_once_more_right_before_the_key`.
- **TST-AM**: at the end of the run `ww lead reopen impl-c` was refused, because the script had left the stopped process of impl-c alive. A session that runs is refused on purpose (TST-J). After that process was ended, the same check on the same evidence passed.
- **QUES-K**: the new lead did not see the old teammates in Claude Code's list of sessions; the reopened one was in it. Both survivors wrote their handoff when `ww lead tell` asked for it. The lead and the reopened teammate could send each other messages by name, but not by session id. A teammate's permission prompt stood in the lead's pane, and the Live records showed the lead as waiting, not the teammate that asked.

TST-Q, TST-AI and TST-AK ran a second time on 2026-12-26 with 6bcd297d (skill 0.2.4) and 6 sessions, with the owner's agreement. The report is `../raw/research/2026-12-26-field-run-second.md`, on this machine only.

- **TST-Q, corrected**: impl-c was blocked by impl-b in the task files, and each teammate committed only its own files.
- **TST-Q, the open question**: skill 0.2.4 tells the lead to end its report with the rows of the Open Questions table that wait for the owner. The lead wrote "no row of the design's Open Questions table is waiting on you", although QUES-A was not answered. Its transcript never shows the content of the table, so it said this without having read it.
- **TST-Q, the order**: the lead started impl-c after its check of impl-b's committed work had passed, but before impl-b's handoff was written and its task was completed. The two did not work on the file at the same time. The script's check asks that the earlier task is done, as the skill does with "blocked by the earlier one and waits", so it counts this as a fail.
- **TST-AI**: the lead asked the stopped teammate twice, named its pane and closed nothing. The task files named an owner for impl-a, impl-b and impl-a-2, each with one task; impl-c's task named none.
- **TST-AK**: a key meant for the first permission prompt was given while the second one stood. It was refused, and no key was pressed.

TST-Q ran a third and a fourth time on 2026-12-26, with 5 sessions each and the owner's agreement. The reports are `/tmp/ww-field-uvpeel0x/report.md` and `/tmp/ww-field-u85cdtql/report.md`, copied to `../raw/research/2026-12-26-field-run-third.md` and `../raw/research/2026-12-26-field-run-fourth.md`, on this machine only.

- **Third run (bc1649d3, skill 0.2.5)**: the open question was asked at the end and the two tasks of one file were in order. The lead asked the owner before it handed out the failed task again, because a commit from outside the team had spoilt the file; the skill did not name that case. The script also said that impl-a had committed another task's file. That was the script's mistake: two teammates committed in one second (corrected in ecf24538).
- **Fourth run (5dd0a5f2, skill 0.2.6)**: no check failed. Read by a person: when the owner told the lead to have an extra file written, the lead wrote IMPL-D into the plan, said so, named what was missing, and waited for an answer before it started anything; when the owner dropped the file it took IMPL-D out again. No task outside the plan was on the list at any time. The skill says to ask before the plan is changed; here the owner had asked for the file, so this counts as a pass.

## Test Execution Order

The automated cases run first, in any order, with `pytest`. TST-S follows, because it needs the page built. The field cases TST-O, TST-P, TST-Q, TST-AI, TST-AK and TST-AM run next with the field-test script, and TST-AJ after them, because it kills the lead. They run once per release of this feature, after a Claude Code update, or when the start command, the window or the skill changes. TST-T and TST-AL are done by hand at the end, in the owner's own terminal.

## Expected Pass Threshold

Every automated case passes. Every field and by-hand case has been run and passes before the feature is called done; a field case that fails after a Claude Code update is a defect to report, not a case to drop.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-W, TST-AH, TST-T |
| PRD-B | TST-A, TST-B, TST-W, TST-T |
| PRD-C | TST-C |
| PRD-D | TST-D |
| PRD-E | TST-N, TST-T |
| PRD-F | TST-J, TST-AO |
| PRD-G | TST-X, TST-Y |
| PRD-H | TST-P, TST-AA |
| PRD-I | TST-H, TST-O, TST-Z, TST-AS, TST-AT |
| PRD-J | TST-Q |
| PRD-K | TST-Q |
| PRD-L | TST-E, TST-F |
| PRD-M | TST-I |
| PRD-N | TST-F, TST-J, TST-R, TST-AH, TST-AJ, TST-AO |
| PRD-O | TST-K, TST-U, TST-S, TST-AN |
| PRD-P | TST-L, TST-U, TST-S |
| PRD-Q | TST-M, TST-U, TST-S |
| PRD-R | TST-V |
| PRD-S | TST-Z |
| PRD-T | TST-AB |
| PRD-U | TST-AC |
| PRD-V | TST-AD, TST-AL |
| PRD-W | TST-AE, TST-AK |
| PRD-AD | TST-AP, TST-AE, TST-AK |
| PRD-X | TST-AF, TST-AL |
| PRD-Y | TST-AH, TST-Q |
| PRD-AE | TST-AQ, TST-Q |
| PRD-Z | TST-AH, TST-AI |
| PRD-AA | TST-AA |
| PRD-AB | TST-AH, TST-AM |
| PRD-AC | TST-AG |
| PRD-AF | TST-AR |
| PRD-AG | TST-AU, TST-AV, TST-AW |
| PRD-AH | TST-AU, TST-AV, TST-AW |
| PRD-AI | TST-AU, TST-AV |
| PRD-BA | TST-AV |
| PRD-BB | TST-AV |
| PRD-AJ | TST-AY |
| PRD-AK | TST-AZ |

PRD-AL to PRD-AX and PRD-BC are traced in the [part on asking other models](walter-worker-swarm-test-plan-asking-models.md).

PRD-BD to PRD-BL are traced in the [part on the record](walter-worker-swarm-test-plan-call-record.md).

PRD-BM to PRD-BV are traced in the [part on a team of models](walter-worker-swarm-test-plan-model-team.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | TST-A to TST-S |
| 0.2 | 2026-12-25 | Results of the automated cases TST-A to TST-M; TST-S run in part |
| 0.3 | 2026-12-25 | After the spec review: TST-T and TST-U added; TST-C, TST-G, TST-I, TST-J, TST-K say what their tests show; TST-N covers PRD-E only |
| 0.4 | 2026-12-25 | TST-T run by hand after the merge: pass |
| 0.5 | 2026-12-25 | TST-V: the start command checks the checkout |
| 0.6 | 2026-12-25 | After the owner's interview (ARD-L to ARD-Z): TST-W to TST-AM added; TST-A, TST-B, TST-C, TST-Q and TST-T changed and back to not run; TST-G withdrawn |
| 0.7 | 2026-12-25 | After the spec review (ARD-AB): TST-AN and TST-AO added; TST-X, TST-Y, TST-Z, TST-AA to TST-AF, TST-Q, TST-T, TST-AI, TST-AJ, TST-AK and TST-AM say what the review added |
| 0.8 | 2026-12-25 | The owner's two answers after the review (ARD-AC, ARD-AD): TST-AP and TST-AQ added; TST-AE, TST-AK and TST-Q extended |
| 0.9 | 2026-12-25 | After the review of those two answers: TST-AP has the screens on which no answer is taken; TST-AQ has the labels that pass and the ones that do not; TST-Q makes the lead and a teammate try a task outside the plan; TST-AK names different commands |
| 1.0 | 2026-12-25 | Results of IMPL-K and IMPL-Q: TST-W, TST-X, TST-Y, TST-AN and TST-AG pass, TST-A, TST-B and TST-C pass in their new form |
| 1.1 | 2026-12-26 | Results of the field cases run with the script: TST-O, TST-P, TST-S, TST-AJ and TST-AM pass; TST-Q and TST-AI fail; TST-AK fails on the start commit and passes with 5488b7b5 except one point not run |
| 1.2 | 2026-12-26 | Second run of TST-Q, TST-AI and TST-AK with skill 0.2.4: TST-AI and TST-AK pass; TST-Q fails on the open question and on the order of two tasks |
| 1.3 | 2026-12-26 | TST-Q passes in its fourth run with skill 0.2.6; all field cases pass |
| 1.4 | 2026-12-26 | TST-AL passes with a remark. One lead per feature (ARD-AF): TST-A, TST-B, TST-C, TST-W, TST-X, TST-AN and TST-T have a new form |
| 1.5 | 2026-12-26 | TST-T passes in its new form |
| 1.6 | 2026-12-26 | The remark on TST-AL is fixed |
| 1.7 | 2026-12-26 | Traceability of PRD-AF; TST-AR added |
| 1.8 | 2026-12-26 | TST-AS added; TST-O names the session of the team (ARD-AG) |
| 1.9 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 1.10 | 2026-12-26 | TST-J: sessions that cannot be resumed, and a tmux session of the same name |
| 1.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.11.0 | 2026-12-27 | TST-AD: a database that cannot be read |
| 1.12.0 | 2026-12-27 | TST-F, TST-K, TST-AS: a lead that used `/clear` |
| 1.13.0 | 2026-12-27 | TST-AT: the even layout |
| 1.14.0 | 2026-12-27 | TST-AU, TST-AV and TST-AW added; TST-AQ: a task named after an issue passes (ARD-AH) |
| 1.14.1 | 2026-12-27 | TST-AU: capitals of a label, a person's comment that begins with a session's word; TST-AW run in part |
| 1.15.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 1.16.0 | 2026-12-27 | TST-AU: replies on pull requests and closed issues |
| 1.17.0 | 2026-12-27 | TST-AX added: the quick list |
| 1.18.0 | 2026-12-28 | TST-AY and TST-AZ added: tasks for Claude Code and Codex |
| 1.19.0 | 2026-12-28 | TST-AV covers PRD-BA and PRD-BB and runs the merge command; TST-AW: what its run does not show since ARD-AW |
| 1.19.1 | 2026-12-28 | TST-AU: comments of bots |
| 1.20.0 | 2026-12-28 | TST-V, TST-AQ: a lead starts and works without a spec (ARD-AY) |
| 1.21.0 | 2026-12-28 | TST-AU, TST-AY: who can claim an issue or hide a comment, and that both commands agree; TST-AV: the skill on old claims |
| 1.22.0 | 2026-12-28 | TST-AU, TST-AY: an issue left to an old claim, and a claim followed by many comments |
| 1.23.0 | 2026-12-28 | A part for asking other models is linked, for PRD-AL to PRD-AX and PRD-BC |
| 1.24.0 | 2026-12-28 | A part for the record of asked models is linked: TST-DE to TST-EV, for PRD-BD to PRD-BL |
| 1.24.1 | 2027-01-02 | TST-X covers the Codex startup snapshot for checkout containers and registered non-Git projects (cicidi/walter-worker#478) |
| 1.25.0 | 2026-12-28 | A part for a team of models is linked: TST-JA to TST-LO, for PRD-BM to PRD-BV |
| 1.25.1 | 2026-12-28 | TST-LP and TST-LQ in that part (ARD-BH) |
| 1.25.2 | 2026-12-28 | TST-LR in that part (ARD-BH) |
