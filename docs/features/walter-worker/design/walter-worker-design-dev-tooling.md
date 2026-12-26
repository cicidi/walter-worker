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

This implements PRD-J. `.github/workflows/ci.yml` starts on every pull request and on every push to `master`. Its six jobs run independently, each with Python 3.11 where it needs Python.

| Job | What it runs | What it catches |
|---|---|---|
| `test` | `pip install -e ".[test]"` and `python -m pytest tests/ -q`, on Linux | A failing test; a test that cannot be loaded without optional packages |
| `browser` | `python -m pytest tests/browser -q` with Chromium, on Linux | A dashboard page that breaks ([analytics-dashboard](../../analytics-dashboard/features/live-sessions/design/live-sessions-design-board.md) DSGN-CP). `COWORKER_BROWSER_TESTS=required` turns a missing browser into a failure; in the job `test` these tests skip |
| `lint` | `ruff check src tests` with ruff 0.15.21 | Unused imports, unused results, and ruff's other default findings |
| `wheel-smoke` | Builds the package file, installs it into an empty environment, runs `coworker --help`, `ww --help`, `coworker analytics create-db` and `coworker status`, and imports the dashboard | Code that works in the source folder and breaks once packaged |
| `shellcheck` | The shell lint tool at severity `warning` over the repository's shell scripts | Shell mistakes in the hooks, the installer, and the commit hook |
| `bats` | `bats tests/setup/ tests/hooks/` on Linux, with `bun` installed | A failing test of the old uninstall script, a session hook, or the OpenCode plugin |

No job runs on a Mac (ARD-N). Who works on a Mac runs `python -m pytest tests/ -q` and `bats tests/setup/ tests/hooks/` there before opening the pull request, and says so in it. A command that works on Linux only is therefore found when somebody works on a Mac, and no longer by GitHub.

Ruff's version is fixed exactly. The shellcheck action comes from the `master` branch of its repository, so its version is not fixed (QUES-H). The workflow file has no test. Whether GitHub refuses a merge when a job fails is UNKNOWN, because that is a setting outside the repository.

### DSGN-F — The test suite

This implements PRD-K and PRD-L, except for QUES-F, QUES-I and QUES-J.

| Folder | Tests |
|---|---|
| `tests/python/` | Commands, configuration, memory, the dashboard's server, and the guard tests |
| `tests/analytics/`, `tests/memory/` | The database and two hooks; the knowledge graph and memory search |
| `tests/browser/` | The dashboard's pages |
| `tests/setup/`, `tests/hooks/` | `bats` files, which pytest does not collect |

**Markers.** A marker is a label by which pytest selects tests. `pyproject.toml` registers four. `real` means that the test asks a real model and needs `DEEPSEEK_API_KEY`. `integration` means that the test uses a real service or store. `real_notes_refresh` and `real_tech_lead_folder` give a test the real function that a fixture otherwise replaces.

**Skips.** A test that needs mem0, a key, a checkout of the-super-lab, `bun`, `tmux` or a browser checks for it and skips. The `test` extra holds `openai` and `networkx`, because modules that the suite loads import them. Not every such test has a marker: `TestExtractAndStore` in `tests/python/test_engine.py` needs a key and has none.

**What a plain run sends.** No setting leaves the marker `real` out, so `python -m pytest tests/` runs every test whose key is present. With `DEEPSEEK_API_KEY` exported, `test_simple_chat_returns_response` in `tests/python/test_llm.py` switches DeepSeek on for itself and sends a real request to it. The other tests of that class ask Claude Haiku through the `claude` command. With the `anthropic` package and `ANTHROPIC_API_KEY`, `TestSDKSubagent` in `tests/memory/test_subagent_memory.py` asks Claude over the network, and one of its tests can send results from the developer's memory store. `GEMINI_API_KEY` alone starts no request that was found. A run that sends nothing to a model is `env -u DEEPSEEK_API_KEY -u GEMINI_API_KEY -u ANTHROPIC_API_KEY python -m pytest tests/ -m "not real"`. The scheduled test run uses the plain command too, but its service is given only `PATH` and `COWORKER_QDRANT_URL` (`src/coworker/service.py:41`), so it gets no key from walter-worker (QUES-J).

**Kept away from real data.** Fixtures, pieces of setup that pytest runs around a test, replace single paths; the home folder as a whole stays.

| Where | What every test there gets |
|---|---|
| `tests/conftest.py`, all tests | Its own knowledge graph (except tests marked `integration`), backup folder, limit counter for automatic skills, live session records, project catalog, options, and settings file; no dashboard password from the shell |
| `tests/python/conftest.py`, that folder only | Also its own analytics database, rules file, and record of managed MCP servers; no background refresh of notes, no tech-lead folder, and no `claude` command unless the test is marked `real` |
| `tests/python/test_installer.py`, `tests/browser/`, the `bats` files | A temporary home folder |

A run with an empty temporary home folder on 2026-12-25 showed what still gets through. `test_cli.py`, `test_cli_import_health.py` and `test_repo_hygiene.py` create `~/.coworker/features/`. `test_cli.py` and `tests/memory/test_graph_core.py` create empty folders under `~/.coworker/memory/`. `test_dashboard.py` and `test_local_files.py` leave a `~/.claude.json`, and `test_handoff.py` leaves a file of the `gh` command, so these tests probably start the real programs. Reading the code shows two more: `test_run_once_returns_expected_keys` in `test_coverage_sweep.py` imports the developer's real transcripts into its temporary database, and the tests marked `integration` search the real memory store and graph on purpose (QUES-F).

### DSGN-G — Lint, and running the checks by hand

This implements PRD-M, except for QUES-G. The repository has no ruff configuration, so ruff's default rules apply. Nothing checks the format: `ruff format --check src tests` would change 209 of 227 files. Nothing runs at commit time.

On a developer's machine the checks are `ruff check src tests`, `python -m pytest tests/`, and `bats tests/setup/ tests/hooks/`. Ruff and `bats` are not part of the `test` extra. No single command runs all six jobs; `coworker check --tests` runs the first two ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-G).

### DSGN-H — Guard tests

This implements PRD-N. A guard test reads the repository itself and fails when a known silent mistake is back.

| Test | Fails when |
|---|---|
| `test_repo_hygiene.py` `test_no_tracked_file_lives_under_a_raw_directory`, `test_raw_scratch_is_gitignored` | A scratch file under `raw/` is tracked, or the ignore rule is gone; 166 files, 4.2 MB, had been published |
| `test_no_source_file_points_at_the_pre_migration_docs_layout`, `test_the_self_evolving_docs_path_is_defined_once`, `test_wrong_history_default_dir_holds_the_real_entries` | Code names a documentation folder that moved |
| `test_no_bash_substitution_inside_python3_c_blocks` | Python text inside a script in `setup/` has a character that the shell acts on; one such pair stopped the installer from writing any hook while it reported success |
| `test_the_two_scripts_agree_on_which_hooks_are_ours` | `setup/uninstall.sh` no longer knows a hook that the old installer wrote. That installer is gone, so its list is a copy in the test |
| `test_the_feature_name_rule_has_one_definition` | The two places that check a feature's name disagree on a set of bad names |
| `test_every_file_a_hook_writes_is_one_an_importer_reads` | A hook writes a file that no importer reads |
| `test_reference_integrity.py` `test_all_script_skill_refs_resolve_in_cli` | A script in `setup/` runs a `coworker` command whose first word is not real |

All but the last are in `test_repo_hygiene.py`. The guards on the text of skills are in [core-cli](../../core-cli/design/core-cli-design-skills.md) DSGN-N. `test_coverage_sweep.py` is no guard: its three tests only prove that one import pass and the insertion of a feature's block run without an error.

No test guards PRD-W, the rule on personal data. It is checked by hand (TST-W).

### DSGN-I — The commit hook for skill versions

`.githooks/pre-commit` serves [core-cli](../../core-cli/prd/core-cli-prd-skills.md) PRD-V. Git runs it only where the setting `core.hooksPath` is `.githooks`, and nothing in the repository sets that (ARD-J). Whether to install it is core-cli QUES-AC.

For each staged `skills/*/SKILL.md` that the last commit has, the hook compares the `version:` line of that commit with the one in the working folder. When they are equal it names the file, says how to bypass the hook, and exits 1, which makes Git refuse the commit. A new skill passes. Tried in a throwaway repository on 2026-12-25, it has three defects (QUES-C):

- A deleted `SKILL.md`, or one without a `version:` line, is refused with no message at all.
- A changed text passes when the new version is in the working folder but not staged, so the commit holds the old version.
- The check that should skip an unchanged text never skips, so a change of the file's mode alone is refused.

### DSGN-J — The scripts

This implements PRD-O, and PRD-P except for QUES-D. The ten files in `scripts/` are not part of the installed package.

| Script | What it does | Writes, deletes or sends | Caller |
|---|---|---|---|
| `migrate_mem0_to_qdrant_server.py` | Copies the memory store in `~/.coworker/memory/vector` to a Qdrant server; exits 1 when a count is too low | Writes to the server at `--url`, by default on this machine | The steps that `coworker memory qdrant-steps` prints, and `setup/qdrant/README.md` |
| `migrate_features.py` | Moves `~/.coworker/initiatives/` to `~/.coworker/features/`; only lists without `--apply`, and refuses when the target exists | Moves the folder | None; a comment in `src/coworker/config.py` names it. To be removed after version 0.2.0 |
| `migrate_frontmatter.py` | Brought the headers of the shipped skills to one shape in commit `3c04eda` | Rewrites `skills/*/SKILL.md` unless `--dry-run` is given. It would now drop `user-invocable` from three skills | None |
| `seed_dashboard.py` | Fills the analytics database with invented sessions | See below | None |
| `bridge_to_obsidian.py` | Writes the analytics database as notes for the program Obsidian | Under `~/obsidian/coworker-brain/wiki/` it first deletes the sessions folder and every note in the folders for skills, tools, projects and features, without a copy | None |
| `decision_extractor.py` | Has a model extract decisions from past Claude Code and OpenCode sessions | Sends up to 14,000 characters of a longer session, and all of one up to 15,000; writes into `~/project/<name>/docs/<name>/` | None |
| `gap_filler.py` | Has a model draft missing documents from the extractor's output | Sends up to 30,000 characters of extracted decisions; writes into the same old folders | None |
| `polish-loop-driver.sh` | Runs an OpenCode agent on the repository every 30 minutes, at most 20 times | Whatever the agent does; sends the repository to Z.ai, and stops unless the setting allows `zai` | None |
| `polish-loop-driver-probe.sh` | Prints the repository path the driver would use | Nothing | None |
| `polish-loop-qa.sh` | Runs pytest in a worktree and looks for removed `PROTECTED:` lines and secrets in the diff | Nothing | None |

Which model the extractor and the gap filler may ask, and when the polish loop may run, is in [install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-D. Both Python scripts ask through the shared model client, which takes keys and passwords out first ([memory-platform](../../memory-platform/design/memory-platform-design.md) DSGN-J).

Three scripts no longer fit the repository (QUES-E). The extractor and the gap filler write to `docs/<name>/`, which became `docs/features/<name>/`, and the gap filler reads one file with the fixed date 2026-07-26. The polish loop needs `docs/state/RUNNER.md`, which is not in the repository.

**`seed_dashboard.py`** opens the database that the setting `session.storage.path` names: `~/.coworker/analytics/analytics.db`, unless the settings file or `COWORKER_ANALYTICS_DB` names another. It asks nothing and makes no copy. In one transaction it runs `DELETE` without a condition on `file_ops`, `tool_calls`, `messages`, `session_summaries`, `session_stats`, `knowledge`, `skills` and `sessions`. Then it imports 25 invented sessions, or the number given as its argument, with summaries and knowledge cards.

Whether the deletion succeeds depends on three tables it does not name. The database refuses to delete a row that another row refers to. If `replies`, `graph_queries` or `knowledge_sessions` holds a row for a session or card, the deletion fails, the script stops, and nothing is lost. Importing a Claude Code session has filled `replies` since commit `16d3728` of 2026-12-14, so a database in daily use is probably spared. A database without such rows loses everything in the eight tables. This was tried on 2026-12-25 with the script's eight statements on temporary databases; the script itself was not run. The protection is an accident of the table layout and not a check in the script (QUES-D).

`seed_dashboard.py` and `bridge_to_obsidian.py` import `src.coworker`, so they start only with the repository root on Python's path, for example as `python3 -m scripts.seed_dashboard` from the root.

## Testing Decisions

The cases are in the [test plan part](../test-plan/walter-worker-test-plan-dev-tooling.md). The workflow file, the commit hook and six of the scripts have no automated test.

## Alternatives Considered

Running the shell tests by hand was the state before commit `543c7c2`; nine of sixteen were failing unnoticed (ARD-H). Leaving ruff's version open was rejected (ARD-I). Turning the commit hook on was put off (ARD-J).

## Drawbacks

The suite is green on a clean machine partly because it skips there. Isolation is a list of paths, so a new file that the code writes under the home folder is unprotected until someone adds a fixture.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A test damages the developer's setup | Fixtures replace the known paths; the home folder is not replaced (QUES-F) |
| Someone runs `seed_dashboard.py` to try the dashboard and loses the session history | None in the script (QUES-D) |
| A developer with exported keys sends requests by running the tests | None; the command that avoids it is in DSGN-F (QUES-J) |
| A new release of shellcheck fails an unchanged repository, as one did before commit `99ffc81` | None (QUES-H) |

## Open Questions

The feature has one table of open questions, in the [entry file](walter-worker-design.md#open-questions). QUES-C to QUES-J there are about this part.

## Reversibility

The workflow, the tests and the hook are files under version control. What some scripts do cannot be taken back: rows that `seed_dashboard.py` deleted, notes that `bridge_to_obsidian.py` deleted, and text that was sent to a model.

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
