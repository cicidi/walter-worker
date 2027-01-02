---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker — Design: developer tooling

This is a part of the [parent design](walter-worker-design.md), whose clauses end at DSGN-D. It meets the [PRD part on developer tooling](../prd/walter-worker-prd-dev-tooling.md) and describes the repository at `07fe388`. Where the repository does not meet a requirement, the text names the open question.

## Problem Statement

walter-worker is developed mostly by AI agents on the author's machine, where every optional package is installed, keys are set, and the home folder holds real data. Three kinds of mistake follow. A change passes there and fails everywhere else: until commit `f2086ae` the suite could not even be loaded on a clean machine. A test damages the developer's own setup: on 2026-11-24 one replaced the real project catalog (PR #25). And a wrong path or command name inside a text ships without any error: the installer once called a command that never existed (commit `d64f86e`).

## Design

### DSGN-E — The checks GitHub runs

This implements PRD-J. `.github/workflows/ci.yml` starts on every pull request and on every push to `master`. Its seven jobs run independently, each with Python 3.11 where it needs Python. The job `macos` runs only on a push.

The CI workflow groups pull request runs by PR number and cancels unfinished runs in the same group. Each push uses its own GitHub run ID, so two pushes to `master` can both finish even if they point to the same commit.

| Job | What it runs | What it catches |
|---|---|---|
| `test` | `pip install -e ".[test]"` and `python -m pytest tests/ -q`, on Linux, started with an empty home folder | A failing test; a test that cannot be loaded without optional packages; anything the tests left in that home folder |
| `browser` | `python -m pytest tests/browser -q` with Chromium, on Linux | A dashboard page that breaks ([analytics-dashboard](../../ui/features/web-dashboard/design/web-dashboard-design-live-board.md) DSGN-CP). `WW_BROWSER_TESTS=required` turns a missing browser into a failure; in the job `test` these tests skip |
| `lint` | `ruff check src tests` with ruff 0.15.21, and on a pull request `.githooks/pre-commit` (DSGN-I) | Unused imports, unused results, and ruff's other default findings; a changed skill without a new version |
| `wheel-smoke` | Builds the package file, installs it into an empty environment, runs `coworker --help`, `ww --help`, `ww analytics create-db` and `ww status`, and imports the dashboard | Code that works in the source folder and breaks once packaged |
| `shellcheck` | The shell lint tool at severity `warning` over the repository's shell scripts | Shell mistakes in the hooks, the installer, and the commit hook |
| `bats` | `bats tests/setup/ tests/hooks/` on Linux, with `bun` installed | A failing test of the old uninstall script, a session hook, or the OpenCode plugin |
| `macos` | `test_tmux_sessions.py`, `test_setup.py`, `test_new_name.py` and `bats tests/hooks/opencode-rules.bats`, on a Mac, after a push to `master` | A test in these files that does not reckon with the login profile, the shell or the tools of macOS |

Only the job `macos` runs on a Mac, and no pull request waits for it (ARD-N, ARD-AG). It has the shell of macOS, bash 3.2, `bats` from npm, and tmux 3.8a as the tmux project builds it, fixed by its checksum. Homebrew has no ready packages for Intel any more and would build tmux and what it needs from source. It fetches the two tmux plugins, so a tmux test that would skip fails, as in the job `test`. It puts a stand-in for an installed Claude Code into `/usr/local/bin`: the login profile of macOS puts that folder first, and no test may run what stands there. It asks for a Mac with Intel (`macos-15-intel`), because GitHub cancels a job that got no machine for 15 minutes (ARD-AG). A step that hangs ends at a limit of its own and leaves its output. A run costs about 5 minutes of a Mac and at most 25. That is an estimate: the job took under 3 minutes on Apple Silicon (run 52446214546), and older jobs took about twice as long on Intel as there. [GitHub's standard machines are free for a public repository](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

Anyone who works on a Mac runs `python -m pytest tests/ -q` and `bats tests/setup/ tests/hooks/` there before opening the pull request, and says so in it. Outside the files of that job, a command that works only on Linux is therefore found when somebody works on a Mac, and not by GitHub.

Ruff's version is fixed exactly. The shellcheck action is fixed to the commit of its version 2.0.0, and the program it downloads to v0.12.0 (QUES-H). `test_skill_versions.py` checks that the workflow names these versions and runs the skill check. `test_ci_workflow.py` checks the concurrency configuration. Whether GitHub refuses a merge when a job fails is UNKNOWN, because that is a setting outside the repository.

### DSGN-F — The test suite

This implements PRD-K and PRD-L, except for QUES-I.

| Folder | Tests |
|---|---|
| `tests/python/` | Commands, configuration, memory, the dashboard's server, and the guard tests |
| `tests/analytics/`, `tests/memory/` | The database and two hooks; the knowledge graph and memory search |
| `tests/browser/` | The dashboard's pages |
| `tests/setup/`, `tests/hooks/` | `bats` files, which pytest does not collect |

**Markers.** A marker is a label by which pytest selects tests. `pyproject.toml` registers four. `real` means that the test needs the API key of a real model; it runs only with `-m real`. `integration` means that the test uses a real service or store. `real_notes_refresh` and `real_tech_lead_folder` give a test the real function that a fixture otherwise replaces.

**Skips.** A test that needs mem0, a key, a checkout of the-super-lab, `bun`, `tmux` or a browser checks for it and skips. The `test` extra holds `openai` and `networkx`, because modules that the suite loads import them.

**A plain run holds no key and asks no model** (QUES-J). `pytest_configure` in `tests/conftest.py` takes every variable whose name contains `API_KEY` or ends in `_TOKEN` out of the environment before a test file is loaded, and gives them back only to a test marked `real`. It leaves out the tests marked `real` unless the choice after `-m` names that marker, even when the choice names another one: `-m "not integration"` runs none of them. So `python -m pytest tests/` sends nothing to a model, whatever the developer has exported, and `python -m pytest tests/ -m real` runs only the tests that ask one. Those send fixed test text; one in `TestSDKSubagent` of `tests/memory/test_subagent_memory.py` can also send results from the developer's memory store to Claude.

**Each test has a home folder of its own** (QUES-F). Before a test file is loaded, `pytest_configure` in `tests/conftest.py` sets `HOME` to a new temporary folder, so a path that a module fixes when it is loaded leads there too. After each test the folder is emptied, and after the run it is deleted. Two folders in the real home are only read, and their places are kept in variables: the browser of the page tests (`PLAYWRIGHT_BROWSERS_PATH`) and the checkout of the-super-lab (`THE_SUPER_LAB_DIR`).

A run that asks for `real` or `integration` after `-m` keeps the real home folder: the first needs the login of `claude`, the second the real memory store and graph. In a plain run, including the scheduled one, the tests marked `integration` that need a filled store are skipped.

**Kept away from real data.** Fixtures, pieces of setup that pytest runs around a test, also replace individual paths. They were there before the home folder was replaced, and they still apply to a run with the real one.

| Where | What every test there gets |
|---|---|
| `tests/conftest.py`, all tests | Its own knowledge graph (except tests marked `integration`), backup folder, limit counter for automatic skills, live session records, project catalog, options, and settings file; no dashboard password from the shell |
| `tests/python/conftest.py`, that folder only | Also its own analytics database, rules file, and record of managed MCP servers; no background refresh of notes, no tech-lead folder, and no `claude` command unless the test is marked `real` |
| `tests/python/test_installer.py`, `tests/browser/`, the `bats` files | A home folder filled for the test |

On 2026-12-25 a run with an empty home folder left files there, some of them from the real programs `claude` and `gh`. The same run on 2026-12-26 left it empty.

### DSGN-G — Lint, and running the checks by hand

This implements PRD-M. The repository has no ruff configuration, so ruff's default rules apply. Nothing checks the format, and `CLAUDE.md` does not ask for it: `ruff format` would change 209 of 227 files (QUES-G). Nothing runs at commit time.

On a developer's machine the checks are `ruff check src tests`, `python -m pytest tests/`, and `bats tests/setup/ tests/hooks/`. Ruff and `bats` are not part of the `test` extra. No single command runs all six jobs; `ww check --tests` runs the first two ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-G).

### DSGN-H — Guard tests

This implements PRD-N. A guard test reads the repository itself and fails when a known silent mistake comes back.

| Test | Fails when |
|---|---|
| `test_repo_hygiene.py` `test_no_tracked_file_lives_under_a_raw_directory`, `test_raw_scratch_is_gitignored` | A scratch file under `raw/` is tracked, or the ignore rule is gone; 166 files, 4.2 MB, had been published |
| `test_no_source_file_points_at_the_pre_migration_docs_layout`, `test_the_self_evolving_docs_path_is_defined_once`, `test_wrong_history_default_dir_holds_the_real_entries` | Code names a documentation folder that moved |
| `test_no_bash_substitution_inside_python3_c_blocks` | Python text inside a script in `setup/` has a character that the shell acts on; one such pair stopped the installer from writing any hook while it reported success |
| `test_the_two_scripts_agree_on_which_hooks_are_ours` | `setup/uninstall.sh` no longer knows a hook that the old installer wrote. That installer is gone, so its list is a copy in the test |
| `test_the_feature_name_rule_has_one_definition` | The two places that check a feature's name disagree on a set of bad names |
| `test_every_file_a_hook_writes_is_one_an_importer_reads` | A hook writes a file that no importer reads |
| `test_reference_integrity.py` `test_all_script_skill_refs_resolve_in_cli` | A script in `setup/` runs a `ww` command whose first word is not real |

All but the last are in `test_repo_hygiene.py`. The guards on the text of skills are in [core-cli](../../core-cli/design/core-cli-design-skills.md) DSGN-N. `test_coverage_sweep.py` is not a guard: its three tests only prove that one import pass and the insertion of a feature's block run without an error.

No test guards PRD-W, the rule on personal data. It is checked by hand (TST-W).

### DSGN-I — The commit hook for skill versions

`.githooks/pre-commit` implements [core-cli](../../core-cli/prd/core-cli-prd-skills.md) PRD-V. It looks at each `skills/*/SKILL.md` that existed before and whose text changed, and refuses when the `version:` line of its header did not change too. It names the file and the reason, even when the header has no such line. A new skill and a deleted one pass, and so does a change of the file's mode alone.

| Who runs it | What it compares |
|---|---|
| CI, in the job `lint` of each pull request: `.githooks/pre-commit origin/<base>` | The branch with the commit where it left the base |
| Git, before a commit, where the setting `core.hooksPath` is `.githooks` | The staged file, not the one in the working folder, with the last commit |

Nothing in the repository sets `core.hooksPath` (ARD-J), and nobody has to set it, because CI makes the same check.

### DSGN-J — The scripts

This implements PRD-O and PRD-P, and PRD-Y and PRD-Z of the [feature list](../prd/walter-worker-prd-feature-list.md). The six files in `scripts/` are not part of the installed package.

| Script | What it does | Writes, deletes or sends | Caller |
|---|---|---|---|
| `migrate_mem0_to_qdrant_server.py` | Copies the memory store in `~/.ww/memory/vector` to a Qdrant server; exits 1 when a count is too low | Writes to the server at `--url`, by default on this machine | The steps that `ww memory qdrant-steps` prints, and `setup/qdrant/README.md` |
| `migrate_features.py` | Moves `~/.ww/initiatives/` to `~/.ww/features/`; only lists without `--apply`, and refuses when the target exists | Moves the folder | None; a comment in `src/ww/config.py` names it. To be removed after version 0.2.0 |
| `migrate_frontmatter.py` | Brought the headers of the shipped skills to one shape in commit `3c04eda` | Rewrites `skills/*/SKILL.md` unless `--dry-run` is given. It would now drop `user-invocable` from three skills | None |
| `seed_dashboard.py` | Fills the analytics database it is given with invented sessions | See below | None |
| `feature_pictures.py` | Draws the pictures of the feature list: it runs the real program in a temporary home folder with invented data and photographs it | Writes `pic/features/`; the temporary folder is deleted at the end | None; by hand, for a new or changed feature |
| `try_ask_tools.py` | Starts the installed Claude Code, Codex and OpenCode the way `ww ask` does and leads them to a service on this machine, to see what comes along with a text and what a model can reach ([walter-worker-swarm PRD-AO](../../walter-worker-swarm/prd/walter-worker-swarm-prd-asking-models.md)). Ends with 1 when a point does not hold | A temporary home folder, deleted at the end | None; by hand, before a release and after an update of one of the three tools |
| `bridge_to_obsidian.py` | Writes the analytics database as notes for the program Obsidian | Under `~/obsidian/coworker-brain/wiki/` it first deletes the sessions folder and every note in the folders for skills, tools, projects and features, without a copy | None |

Five more files were removed on 2026-12-26, because they no longer fitted the repository (QUES-E): the decision extractor and the gap filler, which wrote to `docs/<name>/` instead of `docs/features/<name>/`, and the three files of the polish loop, which needed a file that was never in the repository. They are in the history up to commit `08b78233`. No script sends anything to a model now.

**`seed_dashboard.py`** empties a database and fills it with 25 invented sessions, or the number given as its argument, with summaries and knowledge cards. It fills only the file that `WW_ANALYTICS_DB` names, and refuses the database in use before it opens anything (QUES-D). The database in use is the one that `session.storage.path` gives without that variable. `~/.ww/analytics/analytics.db` always counts as in use too, and so does the one in `~/.coworker`. A link to any of them is also refused. A developer who has set the variable for every shell has named that file and gets no question.

The refusal is needed because the deletion has no other check. In one transaction the script runs `DELETE` without a condition on `file_ops`, `tool_calls`, `messages`, `session_summaries`, `session_stats`, `knowledge`, `skills` and `sessions`. It fails only when `replies`, `graph_queries` or `knowledge_sessions` holds a row that refers to a session or card.

**`feature_pictures.py`** holds one function for each picture, and draws all of them or those named as arguments. The home folder it makes is as long as `/home/you`, which replaces it on the pictures, so that tables stay straight. A command that fails, or a page with a failed address, stops it. Somebody has to look at each changed picture before it is committed: no test can say that nothing private is on it. `tests/python/test_feature_list.py` compares the list, the README, the pictures and the functions.

`seed_dashboard.py` and `bridge_to_obsidian.py` import `src.ww`, so they start only with the repository root on Python's path, for example as `python3 -m scripts.seed_dashboard` from the root.

## Testing Decisions

The cases are in the [test plan part](../test-plan/walter-worker-test-plan-dev-tooling.md). `migrate_features.py`, `migrate_frontmatter.py` and `bridge_to_obsidian.py` have no automated test.

## Alternatives Considered

Before commit `543c7c2` the shell tests were run by hand, and nine of sixteen were failing unnoticed (ARD-H). Leaving ruff's version open was rejected (ARD-I). Turning the commit hook on was put off (ARD-J).

## Drawbacks

The suite is green on a clean machine partly because it skips there. The tests of the real memory store run only when somebody asks for them.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A test damages the developer's setup | Each test has a home folder of its own, and CI fails when something is left in the one the run was started with (DSGN-F) |
| Someone runs `seed_dashboard.py` to try the dashboard and loses the session history | The script refuses the database in use (DSGN-J) |
| A developer with exported keys sends requests by running the tests | The keys are taken out of the environment, and tests marked `real` run only when asked for (DSGN-F) |
| A new release of shellcheck fails an unchanged repository, as one did before commit `99ffc81` | The version is fixed (DSGN-E) |

## Open Questions

The feature has one table of open questions, in the [entry file](walter-worker-design.md#open-questions). QUES-C to QUES-J there are about this part.

## Reversibility

The workflow, the tests and the hook are files under version control. What some scripts do cannot be taken back: rows that `seed_dashboard.py` deleted from the file it was given, notes that `bridge_to_obsidian.py` deleted, and text that was sent to a model.

## Terms

| Term | Meaning |
|---|---|
| Job | One independent part of a GitHub workflow, which runs on a machine of its own |
| Lint | A check that reads code without running it and reports likely mistakes |
| `test` extra | The optional list of packages in `pyproject.toml` that `pip install -e ".[test]"` adds |
| `bats` | A test runner for shell scripts |
| Commit hook | A script Git runs before it records a commit; it can refuse the commit |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | DSGN-E to DSGN-J, written from the repository at `07fe388` |
| 0.2 | 2026-12-26 | DSGN-E: no job runs on a Mac (ARD-N) |
| 0.3 | 2026-12-26 | The clauses name the new requirements PRD-W |
| 0.4 | 2026-12-26 | DSGN-F: a plain run holds no key (QUES-J); DSGN-J: `seed_dashboard.py` refuses the database in use (QUES-D); both built by IMPL-H |
| 0.5 | 2026-12-26 | DSGN-I: the versions of skills are checked in every pull request (core-cli IMPL-S) |
| 0.6 | 2026-12-26 | DSGN-E: the skill check in CI, the fixed shellcheck. DSGN-F: a home folder for each test. DSGN-G: no format check is asked for. DSGN-I: the three defects of the hook are mended. DSGN-J: five scripts left (IMPL-I) |
| 0.7 | 2026-12-26 | The program is called `ww` |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.9.0 | 2026-12-27 | DSGN-J: `feature_pictures.py` (IMPL-T) |
| 0.10.0 | 2026-12-28 | DSGN-J: `try_ask_tools.py` (cicidi/walter-worker#272) |
| 0.11.0 | 2026-12-28 | DSGN-E: the job `macos` (ARD-AG) |
| 0.11.1 | 2026-12-28 | DSGN-E: the job `macos` asks for a Mac with Intel, and its steps have limits |
| 0.11.2 | 2026-12-28 | DSGN-E: where the job `macos` gets tmux and `bats` from |
| 0.11.3 | 2027-01-02 | DSGN-E: group CI runs by pull request and isolate push runs (#482) |
