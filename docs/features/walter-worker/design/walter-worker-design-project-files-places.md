---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Design: every place that names the project files

This list belongs to [DSGN-S](walter-worker-design-project-files.md#dsgn-s). Its line numbers are those of commit `02bca9b0`. It was made with `git grep -nE "CLAUDE(\.local)?\.md|AGENTS(\.[a-z]+)?\.md"`; when a task begins, the same command gives the lines of that day. "Private file" means `CLAUDE.local.md` and "shared file" means `CLAUDE.md`. It finds what is written in this repository. What it cannot find: the user's own `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`, older skills in the user's folder that write a `CLAUDE.md`, and Claude Code's `/init` and `/import` (DSGN-T and DSGN-W deal with them). The pages under `docs/book/html` are built from the documents. The last column names the task of the [plan](../impl-plan/walter-worker-impl-plan-03-project-files.md) that changes the place.

## The program, `src/ww/`

| Place | What it does with the name | Task |
|---|---|---|
| `adapters/claude.py:39,40` | names the private file for the writers of the catalog block, the feature block and the rules, and for the removal of a feature | IMPL-Y |
| `adapters/claude.py:595` | reads and writes the rules in the private file of every checkout | IMPL-Y |
| `adapters/claude.py:499,501,503,582,584,620` | message and comments | IMPL-Y |
| `adapters/claude.py:79` | comment about an old fault; stays | none |
| `analytics/draw_status.py:169` | reads the feature for the status line; comment in line 5 | IMPL-W |
| `analytics/hooks/feature_gate.py:204` | reads the feature for the edit gate, the PR mode and the task gate | IMPL-W |
| `analytics/hooks/feature_gate.py:194,235,245` | lets an edit of the private file through; comment in line 234 | IMPL-W |
| `analytics/hooks/feature_gate.py:306` | the text of a refusal | IMPL-W |
| `analytics/hooks/on-session-start.sh:172` | reads the private file: feature, tracker issue, and the text for Codex and OpenCode | IMPL-W |
| `analytics/hooks/on-session-start.sh:251,252` | looks for private files in the folders above | IMPL-W |
| `analytics/hooks/on-session-start.sh:259,260` | tells Codex to read a shared file that has no `AGENTS.md` beside it | IMPL-W |
| `analytics/hooks/on-session-start.sh:204,205,211,217,223,230,254,255,265,374` | texts for the model; comments in 6, 8, 15, 28, 30, 31, 245, 258, 363, 468 | IMPL-W |
| `analytics/hooks/on-user-prompt.sh:38` | reads the feature before it names the other sessions | IMPL-W |
| `analytics/hooks/task_gate.py:58` | the text of a refusal | IMPL-W |
| `analytics/import_data.py:58` | reads the feature of an imported session; comment in 54 | IMPL-W |
| `autoworker/engine.py:127` | writes the block of past mistakes into the private file of the home folder; texts in 120, 130, 251 | IMPL-Y |
| `cli.py:290` | `ww init` reads and writes the private file; messages and comments in 296, 307, 310, 314 | IMPL-Y |
| `cli.py:316,328` | `ww init` puts it into `.gitignore`; from then on into the repository's `info/exclude` | IMPL-Y |
| `cli.py:330,331,332` | `ww init` prints the command that makes the two shared files | IMPL-AC |
| `cli.py:361` | takes a folder with a private file for a project (`ww state-update`); comment in 344 | IMPL-W |
| `cli.py:1507` | removes a feature from the private file, by way of `adapters/claude.py`; comment in 1485 | IMPL-Y |
| `cli.py:777,779,780,787` | help and message of `ww upgrade` | IMPL-Z |
| `cli_analytics.py:154`, `cli_purge.py:41` | comment; help | IMPL-AC |
| `dashboard/local_files.py:18` | the files at the top of a checkout that the page may show | IMPL-W |
| `dashboard/queries_memory_roi.py:242` | reads the memory block in the home folder; comment in 11 | IMPL-W |
| `dashboard/spec_progress.py:90,284` | reads the feature and counts the lines; comment in 88 | IMPL-W |
| `dashboard/static/app/pages-core.js:362,452` | name and link of the tile | IMPL-W |
| `dashboard/static/app/pages-memory.js:124`, `pages-rules.js:67` | texts | IMPL-AC |
| `facts.py:80` | reads the feature of the other checkouts | IMPL-W |
| `features/manager.py:20` | reads the active feature; comments in 108, 130 | IMPL-W |
| `features/worktree.py:181` | copies the private file into a new worktree; comments in 18, 152, 173 | IMPL-Y |
| `lead.py:94,514` | reads the feature and the tracker issue; the text of a refusal; text in 221, comment in 92 | IMPL-W |
| `marker_migration.py:61` | `ww upgrade` rewrites old markers; comments in 3, 10, 11, 46 | IMPL-Z |
| `memory/cli_memory.py:600` | writes the memory block into the private file of the home folder; help in 593 | IMPL-Y |
| `memory/inject.py:1,4,28,72,75,84,123,279`, `memory/wrong_history.py:4,128`, `memory/__init__.py:9` | comments and one log line; the path comes from the caller | IMPL-AC |
| `memory/llm.py:337`, `backup.py:222`, `semantic_merge.py:1,208,250` | comments about Claude Code's own files; stay | none |
| `memory/validate.py:125` | tells a model not to read the private file | IMPL-AC |
| `purge.py:173` | takes our blocks out of every private file; comments in 11, 44, 161. What the uninstaller says (PRD-AR) is IMPL-Z | IMPL-W |
| `rules.py:4,164`, `settings.py:174` | comments; the help of a setting | IMPL-AC |
| `tasks.py:249` | the text of a task handed to an agent | IMPL-AC |
| `templates/global_claude_md.py:156,160,169` | the template for the user's own file names a project's files; line 175 names `~/.claude/CLAUDE.md` and stays | IMPL-AC |
| `templates/local_claude_md.py:44,83` | comments | IMPL-AC |
| `templates/project_claude_md.py:7,32,39,57,67` | the template of a project's shared rules | IMPL-AC |
| `tracker.py:65` | reads the `tracker:` line; line 66 reads `~/.claude/CLAUDE.md` and stays; comment in 5 | IMPL-W |
| `tui/board.py:166,558` | the file in the terminal dashboard | IMPL-W |
| `tui/pages.py:630,778` | texts | IMPL-AC |

## Plugins and setup

| Place | What it does with the name | Task |
|---|---|---|
| `.opencode/coworker-analytics/index.ts:89` | asks the start script again when a private file changed; comment in 85 | IMPL-W |
| `hooks/hooks.json` | names no file, and gets the two new entries of DSGN-R. The plugin for Codex uses the same `hooks.json` | IMPL-X |
| `setup/opencode-cursor.sh` | names none of the files; Cursor gets only skills from it | none |
| `setup/uninstall.sh:41` | comment about the old installer; stays | none |
| `scripts/seed_dashboard.py:49` | invented data for pictures | IMPL-AC |

## Not there yet

These places name none of the files today and change all the same: `models.py:93-106`, `cli.py:1012-1063` and `cli_check.py` get the kind of a project and the check (IMPL-AA, IMPL-AB). `features/worktree.py:133-140` and `hooks/hooks.json` get what a company project needs, and so does `.opencode/coworker-analytics/index.ts` (IMPL-AG).

## Skills and documents

| Place | Task |
|---|---|
| `skills/dashboard/SKILL.md:81,101`, `skills/init/SKILL.md:31,32,34`, `skills/project/SKILL.md:71`, `skills/walter-worker-fix/SKILL.md:29,58`, `skills/worktree-lead/SKILL.md:20,23` | IMPL-AC |
| `AGENTS.md:9,32,38,54`, `CLAUDE.md:1`, `.gitignore:34` | IMPL-AE |
| `README.md:5,35,87,129,135,214,216,263` | IMPL-AC |
| `coworker-blueprint.md`, 62 lines | IMPL-AC |
| `CHANGELOG.md:34,38` are history and stay | none |

Specifications that state the current state, without decision histories, change logs and finished tasks:

| Feature | Lines | Task |
|---|---|---|
| analytics-listener | `design/analytics-listener-design.md:87,89` | IMPL-AC |
| autoworker | `design/autoworker-design.md:40,42,119,125` | IMPL-AC |
| core-cli | `design/core-cli-design.md:28,36,82,125,137,203`; `prd/core-cli-prd.md:14,32,41,46,48`; `prd/core-cli-prd-skills.md:40`; `test-plan/core-cli-test-plan.md:19,28` | IMPL-AC |
| feature-system | `design/feature-system-design.md:20,28,62,64,70,78,79,88,94,114,146,210,214,224,244,246,257,262,280`; `design/feature-system-design-pr-mode.md:140`; `design/feature-system-design-standing-rules.md:43,49,51,61,65,69,77,94`; `prd/feature-system-prd.md:14,22,47,52,57,58,71,76,80`; `prd/feature-system-prd-standing-rules.md:16,26,39,43,44`; `test-plan/feature-system-test-plan.md:43,128`; `test-plan/feature-system-test-plan-standing-rules.md:31` | IMPL-AC |
| install-and-uninstall | `design/install-and-uninstall-design.md:131,132,146,148,150,151,200,202,267,303,304,307`; `prd/install-and-uninstall-prd.md:56,74`; `test-plan/install-and-uninstall-test-plan.md:29,32,33,40` | IMPL-AC |
| memory-platform | `design/memory-platform-design.md:156,158,160,189,280,296`; `prd/memory-platform-prd.md:14,49` | IMPL-AC |
| web-dashboard | `design/web-dashboard-design-live-board.md:139,154,233,244,259`; `design/web-dashboard-design-live-sessions.md:51`; `design/web-dashboard-design.md:326,358`; `design/web-dashboard-design-session-search.md:106`; `design/web-dashboard-design-usage-pages.md:49`; `prd/web-dashboard-prd-live-sessions.md:42,59`; `prd/web-dashboard-prd-session-search.md:55`; `test-plan/web-dashboard-test-plan-live-sessions.md:31`; `test-plan/web-dashboard-test-plan-session-search.md:26` | IMPL-AC |
| walter-worker | `design/walter-worker-design-dev-tooling.md:70`; `design/walter-worker-design.md:48,125,194,219`; `design/walter-worker-design-other-agents.md:16,20,30,31,32,34,38,39,40,54,56,74`; `prd/walter-worker-prd-dev-tooling.md:47`; `prd/walter-worker-prd-other-agents.md:45`; `test-plan/walter-worker-test-plan.md:41` | IMPL-AC |
| walter-worker-swarm | `design/walter-worker-swarm-design.md:41,55,66,88,134,431,448,462`; `prd/walter-worker-swarm-prd.md:57,70,72`; `test-plan/walter-worker-swarm-test-plan.md:36,62` | IMPL-AC |

## Tests

53 files hold 350 lines with an old name. With the lines that name `AGENTS.md` the search finds 54 files and 357 lines. Most make a private file for the program to read. A test changes in the task that changes its subject; one case that reads the old name stays for each reader, because DSGN-S still reads it. `tests/python/test_repo_hygiene.py:256-259` asks for this repository's `CLAUDE.md` and changes in IMPL-AE.

- `tests/analytics/test_data.py:12`
- `tests/analytics/test_hooks.py:718,858,865,877,882,890,892,895`
- `tests/browser/conftest.py:164,165`
- `tests/browser/test_pages.py:394,1706`
- `tests/field/field.py:42`
- `tests/field/world.py:32,88,159,160,164,188`
- `tests/hooks/on-pre-tool.bats:56,166`
- `tests/hooks/on-session-start.bats:14,60,70,71,77,85,92,100,107,115,168,181,192,203,212,423,424,427,428,433,439,440,443,444,446,450,451,478,485,493,496,499,545,556,589,598,607,628,646,700,729,737`
- `tests/hooks/opencode-rules.bats:104,145,197,217`
- `tests/python/conftest.py:56,258,269`
- `tests/python/test_backup.py:276,280`
- `tests/python/test_claude_adapter.py:37,43,74,79,98,706,709,725,729,735,736,739,743,747,750,751,758,761,776,779,795,820,832,855,1135`
- `tests/python/test_cli.py:82,84,90,91,94,108,137,343,759,1933,2122,2135,2341,2358,2367,2373,2374,2624,2630,2660`
- `tests/python/test_cloud_switch.py:153`
- `tests/python/test_curator.py:206`
- `tests/python/test_dashboard.py:478`
- `tests/python/test_dashboard_v2.py:440,519,545,1072`
- `tests/python/test_draw_status.py:49`
- `tests/python/test_facts.py:169,261,268,269`
- `tests/python/test_feature_gate.py:37,71,82,98,111,117,119,146,150,151,162,331,359,382,389,390,394`
- `tests/python/test_features_manager.py:164,165,253,266,281`
- `tests/python/test_feature_worktree.py:25,142,144,171,172,182,189,198,218,233,250,259,271,274,280,287,300,302,320,332,338,339,351,372,374`
- `tests/python/test_handoff.py:37,135,550,700,747`
- `tests/python/test_import_data.py:1204`
- `tests/python/test_init_command.py:1,19,25,26,30,36,40,42`
- `tests/python/test_injection.py:136`
- `tests/python/test_inject.py:1,52,60,72,82,89,101,111`
- `tests/python/test_lead_brief.py:30,92,203,229`
- `tests/python/test_lead_start.py:20,27,140,143`
- `tests/python/test_local_claude_md.py:151`
- `tests/python/test_local_files.py:15,17,46,48,56,60`
- `tests/python/test_marker_migration.py:81,83,89,99,107,116,117,122,123,124,129,150,171`
- `tests/python/test_new_name.py:972`
- `tests/python/test_own_marker.py:32,92,98,128`
- `tests/python/test_purge.py:80,81,97,247,248,297,306,307,319,443,444,448,451,520,529,537`
- `tests/python/test_repo_hygiene.py:88,256,257,258,259`
- `tests/python/test_rules.py:1,66,75,77,86,93,160,162,171,173,182,190,301,314,317,318,319,324,326,334,372,377,394,395,396,400,417,418,420,421,443,444`
- `tests/python/test_semantic_merge.py:21,37,402`
- `tests/python/test_session_start_peers.py:174`
- `tests/python/test_skill_factory_integration.py:186,193,196`
- `tests/python/test_spec_progress.py:141,151,165,191,193`
- `tests/python/test_state_update.py:62,69,79,83`
- `tests/python/test_task_gate.py:74,140`
- `tests/python/test_tasks.py:292`
- `tests/python/test_templates.py:55,65,66,94,99,110`
- `tests/python/test_tracker.py:110,115,126,132,134,139,146,148,230,307,339,356,378,381,401`
- `tests/python/test_tst_n_no_claude_md_writes.py:1,3,7,8,37,41,75,92,95`
- `tests/python/test_tst_v_non_interference.py:4,37,90`
- `tests/python/test_upgrade_command.py:1,15,23,60`
- `tests/python/test_worktree_lead_skill.py:58`
- `tests/setup/test_uninstall.bats:22,76,78,87`
- `tests/tui/test_look.py:100`
- `tests/tui/test_tui.py:418,635`

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | The list at `02bca9b0` (cicidi/walter-worker#286) |
| 0.2.0 | 2026-12-28 | Lines of `02bca9b0`; what a search cannot find; the tasks of the changed plan |
| 0.2.1 | 2026-12-28 | Lines of `02bca9b0`; `ww init` leaves `.gitignore` alone |
| 0.2.2 | 2026-12-28 | The places of IMPL-AG |
