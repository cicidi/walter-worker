---
feature: dev-tooling
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Dev Tooling — Design

Requirements are in the [PRD](../prd/dev-tooling-prd.md). Decisions are in the [decision history](../decision-history/dev-tooling-decision-history.md). Behavior below was read from the workflow file, the test files, the hook, and the scripts at commit `aee499f`; every file path in this document names a file at that commit. No script, no test, and no workflow was run for this document. Where the repository does not meet a requirement, the gap is an Open Question, and this document does not pick a side.

Terms such as hook and skill are defined in the [parent glossary](../../../design/walter-worker-design.md#glossary); terms used only here are in [Terms](#terms).

## Problem Statement

walter-worker is developed mostly by AI agents working on the author's machine, where every optional package is installed, every API key is set, and the home folder holds real data. Three kinds of mistake follow from that. A change can pass on that machine and fail everywhere else: commit `f2086ae` found that the suite could not even be collected on a clean machine. A test can damage the developer's own setup: on 2026-11-24 a test overwrote the real project catalog (walter-worker PR #25). And a mistake can ship with no error at all, because it is a wrong path or a wrong command name inside text: the installer called a command that never existed, and "silent error swallowed" hid it (commit `d64f86e`).

## Solution

GitHub runs five checks on every pull request and every push to `master`. The test suite skips, instead of failing, when an optional package, a key, or the-super-lab checkout is missing, and it redirects the files walter-worker writes into temporary folders. Each silent mistake that was found got a guard test. A commit hook for skill versions is kept in the repository, but is not active. The scripts under `scripts/` are one-off or personal tools; this design lists what each does, because most of them are not called by anything.

## User Stories

The user stories are in the [PRD](../prd/dev-tooling-prd.md#user-stories).

## Implementation Decisions

The checks run on GitHub's machines, not only on the author's, so that "green" means green for anyone (ARD-A, ARD-D). Tests reach an installed walter-worker only through a temporary home folder (ARD-B). The shell tests run in CI because pytest does not collect them and nothing else ran them (ARD-E). The lint tool's version is fixed (ARD-F). A silent mistake is answered with a guard test, not only with a fix (ARD-C). The commit hook stays off until the owner decides and its defects are fixed (ARD-G).

## Design

### DSGN-A — The checks GitHub runs

The file `.github/workflows/ci.yml` defines one workflow, named CI. It starts on every pull request and on every push to the branch `master`. It has five jobs, which run independently on GitHub's `ubuntu-latest` machines; one job's failure does not stop the others.

| Job | What it runs | What it catches |
|---|---|---|
| `test` | With Python 3.11: `pip install -e ".[test]"`, then `python -m pytest tests/ -q` | A failing Python test, and a test that cannot be collected without optional packages |
| `lint` | `pip install ruff==0.15.21`, then `ruff check src tests` | Unused imports, unused results, and the other findings of ruff's default rules (DSGN-C) |
| `wheel-smoke` | Builds the installable package file (a wheel), installs it into a fresh virtual environment, and runs `coworker --help`, `coworker analytics create-db`, and `coworker status` | Code that works from the source folder and breaks once packaged, such as a missing data file |
| `shellcheck` | The `ludeeus/action-shellcheck` action at severity `warning`, over the repository's shell scripts, with `setup/install.sh`, `setup/update.sh`, and `setup/uninstall.sh` named explicitly | Shell mistakes in the installer scripts, the hooks, and the commit hook |
| `bats` | Installs `bats` and `bun`, then `bats tests/setup/ tests/hooks/` | A failing shell test of the installer, the updater, the uninstaller, or a hook |

The workflow fixes the version of ruff and of the `actions/checkout`, `actions/setup-python`, and `oven-sh/setup-bun` actions by major version. It takes the shellcheck action from that action's `master` branch, so its version is not fixed (QUES-I). Only Python 3.11 is tested, which is also the oldest version `pyproject.toml` allows.

On GitHub's machines no provider key is set and no the-super-lab checkout exists, so the tests that need them are skipped there (DSGN-B, QUES-J). Whether GitHub is configured to refuse a merge when a job fails is a repository setting that is not stored in the repository; it is UNKNOWN. This implements PRD-A.

### DSGN-B — How the tests are laid out, marked, and kept away from real data

| Folder | Contents at `aee499f` | Run by |
|---|---|---|
| `tests/python/` | 55 pytest files: commands, configuration, memory, hooks called from Python, and the guard tests | The `test` job |
| `tests/analytics/` | 6 pytest files: the installer, the hooks, and the dashboard's data | The `test` job |
| `tests/memory/` | 4 pytest files: the knowledge graph and memory queries | The `test` job |
| `tests/setup/` | 3 bats files with 72 shell tests of `install.sh`, `uninstall.sh`, and `update.sh` | The `bats` job |
| `tests/hooks/` | 4 bats files with 36 shell tests of the session hooks and the OpenCode plugin | The `bats` job |

`pyproject.toml` configures pytest only by registering three markers. A marker is a label on a test that lets a run select or leave out that test.

| Marker | Meaning | Where it is used |
|---|---|---|
| `real` | The test needs a real `DEEPSEEK_API_KEY` and calls the provider | Tests in `test_llm.py`, `test_capture.py`, and `test_mem0_client.py` under `tests/python/` |
| `integration` | The test uses a real outside service or store, such as mem0, and is skipped when it is unavailable | Eight tests in `tests/memory/` |
| `real_notes_refresh` | The test wants the real background refresh of notes, which a fixture otherwise replaces | Three tests in `tests/python/test_inject.py`; read by a fixture in `tests/python/conftest.py` |

There is no setting that selects or excludes a marker by default, so `python -m pytest tests/` attempts every test. A test that needs something optional checks for it and skips: the mem0 tests skip when the `mem0` package or the key is absent (commit `663d189`), the the-super-lab checks skip when the checkout is absent, and one group of OpenCode plugin tests skips without `bun`. The `test` extra installs `openai` and `networkx` as well as pytest, because the suite imports modules that need them when it is collected (commit `f2086ae`). This implements PRD-B.

Isolation is done by fixtures, which are pieces of setup that pytest runs around a test.

| Where | What is redirected |
|---|---|
| `tests/conftest.py`, every pytest test | The dashboard password taken from the shell is removed, and the project catalog is pointed away from the real one |
| `tests/conftest.py`, the fixture `installed_home` | Tests that need an installed walter-worker run `setup/install.sh --global` once into a temporary home folder with a small stand-in for the-super-lab, and never touch the network |
| `tests/python/conftest.py`, every test in `tests/python/` | Six things go to temporary files: the record of managed MCP servers, the backup folder, the analytics database, the rules file, the project catalog, and the background refresh of notes, which is replaced by a stand-in |
| `tests/analytics/` and the bats files | Each test sets its own temporary home folder or database |

The home folder itself is not replaced for every test: a pytest test that calls code which reads `~/.claude` or `~/.coworker` directly, and for which no fixture above applies, reads the real folder. Two places are known. `tests/python/test_coverage_sweep.py` `test_run_once_returns_expected_keys` runs one full import pass, which reads the real `~/.claude/projects` and `~/.coworker/analytics/sessions` and writes what it finds into the temporary database. `tests/memory/test_memory_integration.py` asks the real memory store and the real graph file whether they hold data, and runs its tests against them when they do. Both contradict the rule in the header of `tests/conftest.py` (QUES-G; the core CLI design tracks the general gap as its QUES-X). PRD-C is therefore met only where a fixture applies.

### DSGN-C — Lint

The lint check is `ruff check src tests` with ruff 0.15.21. The repository has no ruff configuration, neither in `pyproject.toml` nor in a `ruff.toml`, so ruff's default rule set applies. The version is fixed in the workflow file "so that a new ruff release cannot turn master red", as the comment on the job says. The job was added after 73 findings had piled up in the tests, two of them results that a test assigned and never checked (commit `78f0335`).

There is no format check: nothing runs `ruff format --check` or another formatter. The repository's `CLAUDE.md` tells every agent that "Code must pass lint and format checks before commit" (QUES-H). Lint runs in CI and in the scheduled test run of the [health check](../../health-check/design/health-check-design.md) (clause DSGN-F there); nothing runs it at commit time. This implements the lint half of PRD-D.

### DSGN-D — Guard tests

A guard test does not test a feature. It reads the repository itself and fails when a known kind of silent mistake is present. The three files the task names are below, with the mistake each test exists for, taken from the test's own header or its commit.

**`tests/python/test_repo_hygiene.py`** has ten tests.

| Test | Fails when | Mistake it comes from |
|---|---|---|
| `test_no_tracked_file_lives_under_a_raw_directory`, `test_raw_scratch_is_gitignored` | A file under a `raw/` folder in `docs/` is tracked, or the ignore rule for it is gone | 166 scratch files, 4.2 MB, had drifted into the published tree (commit `99c6442`) |
| `test_no_source_file_points_at_the_pre_migration_docs_layout` | Source code names `docs/<feature>/` where the layout is now `docs/features/<feature>/` | Seven references survived the move and failed without an error |
| `test_wrong_history_default_dir_holds_the_real_entries` | The default folder for wrong-history entries does not hold the real entries | The folder named did not exist, so every read found nothing |
| `test_no_shipped_skill_names_the_renamed_repo_as_a_path` | A bundle skill names a path of the skill repository's old name | The upgrade skill pointed at three dead paths |
| `test_no_bash_substitution_inside_python3_c_blocks` | A shell script has a character the shell acts on, such as a backtick, inside an inline Python block | A backtick pair ran a command in the middle of the installer's Python, so no hooks were written while the installer reported success |
| `test_the_two_scripts_agree_on_which_hooks_are_ours` | `install.sh` and `uninstall.sh` list different hooks as walter-worker's | Two copies of one fact |
| `test_the_feature_name_rule_has_one_definition` | The two places that check a feature's name do not reject the same bad names | The rule was written twice, with two error messages |
| `test_the_self_evolving_docs_path_is_defined_once` | A module spells the self-evolving-agent docs path by hand | Five modules broke at once when the path moved |
| `test_every_file_a_hook_writes_is_one_an_importer_reads` | A hook writes a file name that no importer reads, or the reverse | The two sides are connected only by spelling |

**`tests/python/test_reference_integrity.py`** has two tests. `test_all_script_skill_refs_resolve_in_cli` fails when a `coworker` command in a `setup/*.sh` script, outside its printed messages, is not a real command; it comes from the installer's call to `coworker import-mcp`, a command that never existed (commit `d64f86e`). `test_all_skill_code_refs_resolve_in_cli` does the same for the code blocks of the bundle skills and is specified in the [skill commands design](../../skill-commands/design/skill-commands-design.md), clause DSGN-C. Both accept a reference when its first word is a real command or group.

**`tests/python/test_coverage_sweep.py`** is different in kind. Its header calls it "smoke tests for previously untested paths": four tests that only prove a code path runs without an error. They cover one import pass, the dashboard's overview query on an empty database, and adding the walter-worker block to a `CLAUDE.md` once and twice. It guards nothing about the repository, and its first test reads the developer's real folders (DSGN-B, QUES-G). It was added with commit `758fdd8`.

Other guard tests exist in other files, for example the check that the global template names only shipped skills; they are specified with the feature they protect. This implements PRD-E.

### DSGN-E — The commit hook for skill versions

`.githooks/pre-commit` is a shell script that Git runs before a commit when the repository's setting `core.hooksPath` is `.githooks`. For each staged file matching `skills/*/SKILL.md` that already exists in the last commit, it compares the `version:` line of the last commit with the `version:` line of the file in the working folder. When the two are equal it prints `ERROR: <file> — body changed but version not bumped (was <version>)`, and after all files it prints how to bypass the hook with `git commit --no-verify` and exits 1, which makes Git refuse the commit. A new skill file is skipped. A commit that stages no skill file passes at once.

The hook is not active. Nothing in the repository sets `core.hooksPath`: no installer step, no workflow, no test, and no line in the README or `CLAUDE.md`. In the worktree this document was written in, `git config --get core.hooksPath` returns nothing. A research note of 2026-12-05 proposed turning it on and recorded the outcome as not done, because turning it on changes every session that shares the clone, "so it waits for the user" (QUES-A, ARD-G).

The same note's review ran the hook in a throwaway repository and found three defects, which reading the script confirms (QUES-B). When a staged `SKILL.md` is deleted or has no `version:` line, the hook exits 1 without printing anything, because the script stops at the first failing command and the search for the line fails; the message written for a missing version is never reached. The hook reads the file in the working folder, not the staged content, so a commit that stages a changed body while the version change is left unstaged passes. And the test meant to skip a file whose content is unchanged always succeeds, so it has no effect.

CI lints the hook with shellcheck and does not run it (commit `99ffc81`). PRD-F is therefore not met today: no commit is refused.

### DSGN-F — The scripts

`scripts/` holds ten files. They are not part of the installed package: `pyproject.toml` packages only `src/`. "Caller" below means a file in `src/`, `setup/`, `.github/`, `tests/`, the README, or `CLAUDE.md` that runs or names the script.

| Script | What it is for | Reads | Writes or sends | Caller |
|---|---|---|---|---|
| `migrate_mem0_to_qdrant_server.py` | Copies the stored memory vectors from the local folder to a Qdrant server, without computing them again, and exits 1 when the counts differ | `~/.coworker/memory/vector` | The Qdrant server at `--url`, by default `http://localhost:6333` | `setup/qdrant/README.md` tells the user to run it; tested by `tests/python/test_migrate_mem0_to_qdrant_server.py` |
| `migrate_features.py` | Moves `~/.coworker/initiatives/` to `~/.coworker/features/` after the rename of the concept; shows what it would do unless `--apply` is given, and refuses when the target exists | `~/.coworker/initiatives/` | `~/.coworker/features/` | Named in a comment in `src/coworker/config.py`; its header says to remove it after version 0.2.0, and the package is at 0.1.0 |
| `migrate_frontmatter.py` | The one-off migration of `skills/*/SKILL.md` to the frontmatter schema, used by commit `3c04eda` | `skills/*/SKILL.md` | Rewrites those files, unless `--dry-run` is given | None. It keeps only the schema's keys, so a run today would remove the extra key of the `status` skill (QUES-E; inference from the code) |
| `seed_dashboard.py` | Fills the analytics database with 25 invented sessions, summaries, and knowledge cards, for looking at the dashboard | Nothing | Deletes every row of eight tables of the analytics database, then inserts the invented rows (QUES-C) | None. Named in a docstring in `src/coworker/analytics/repair.py` and in a message `bridge_to_obsidian.py` prints |
| `bridge_to_obsidian.py` | Exports the analytics database into notes for the Obsidian note-taking program | The analytics database | Files under `~/obsidian/coworker-brain/`; it deletes and recreates the sessions folder there on each run. No network | None. It must be run from the repository root |
| `decision_extractor.py` | Extracts decisions from past session transcripts and writes per-day decision files; it produced the dated decision files under older `docs/` folders | `~/.claude/projects/*/*.jsonl`, OpenCode's database, and each project's `git log` | Sends each transcript to DeepSeek (QUES-D); writes into `docs/<project>/` folders of projects under `~/project/` | None |
| `gap_filler.py` | Writes a draft of each missing document type for a project from the extractor's output | One extractor output file with a fixed date, `2026-07-26` | Sends up to 30,000 characters of extracted decisions to DeepSeek; writes `<project>-<type>.md` files | None |
| `polish-loop-driver.sh` | Starts an OpenCode agent every 30 minutes, up to 20 times, with the instructions in `docs/state/RUNNER.md` | `docs/state/RUNNER.md`, which is not in the repository | `docs/state/loop.log`; whatever the agent does | None |
| `polish-loop-driver-probe.sh` | Prints the repository path the driver would use; a 13-line fragment | Nothing | Nothing | None |
| `polish-loop-qa.sh` | Runs pytest in a worktree, then fails when the diff against the branch `fix/fix-plan-round1` removes a `PROTECTED:` line or adds something that looks like a secret | The Git history | Nothing | None |

Two scripts send session content off the machine, and neither is named in any other specification. `decision_extractor.py` sends one request per session to `https://api.deepseek.com`, model `deepseek-v4-flash`, with the key from `DEEPSEEK_API_KEY`. The request holds the session's user and assistant text with tool inputs cut to 150 characters and tool results left out: the whole text when it is at most 15,000 characters, and otherwise the first 4,000 and the last 10,000 characters. `gap_filler.py` sends decisions that were already extracted, not transcripts, to the same provider and model. This documents them as PRD-H requires; whether they should exist is QUES-D.

One script destroys data without being asked twice. `seed_dashboard.py` opens the configured analytics database, which is the real `~/.coworker/analytics/analytics.db` unless `COWORKER_ANALYTICS_DB` is set, and deletes all sessions, messages, tool calls, file operations, statistics, summaries, knowledge cards, and skills before it inserts invented ones. It asks no question and takes no copy. The docstring of `src/coworker/analytics/repair.py` records that seeded rows once "sat among real sessions". This does not meet PRD-H (QUES-C).

Only one script is recommended or tested by anything in the repository: the Qdrant migration. `migrate_features.py` is named only by a comment that says to remove it. The other eight have no caller, and three of them no longer fit the repository at `aee499f`: the extractor and the gap filler write into a `docs/<project>/` layout that was replaced by `docs/features/<feature>/`, the gap filler also reads a file with a fixed date, and the driver needs a file that is not shipped (QUES-F). This table implements PRD-G.

### DSGN-G — Running the checks on a developer's machine

The README gives two commands: `pip install -e ".[test]"` and `python -m pytest tests/ -v`. The lint check is run the same way as in CI, `ruff check src tests`, after installing ruff; ruff is not part of the `test` extra. The shell tests need `bats` and are run with `bats tests/setup/ tests/hooks/`. No single command runs all five checks locally, and there is no Makefile or task file.

`coworker check --tests` runs the lint check and the Python tests in the source checkout and records the result for the next session; it belongs to the [health check design](../../health-check/design/health-check-design.md), clause DSGN-F there. The repository's `CLAUDE.md` tells an agent to "run lint + tests" after every code change and never to push to `master`.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether the commit hook is turned on, and where | 人决定 | QUES-A; research note of 2026-12-05 says it waits for the user |
| Whether GitHub refuses a merge when a CI job fails | AI 查 | UNKNOWN; a repository setting, not in the repository, not checked |
| Which scripts are kept, moved, or deleted | 人决定 | QUES-F |
| Whether sending transcripts to DeepSeek from a script is acceptable | 人决定 | QUES-D; parent PRD-H |
| Whether a format check is wanted, and with which tool | 人决定 | QUES-H |
| Which tests read the real home folder beyond the two found | AI 查 | QUES-G; only two were found by reading, the suite was not run under a watcher |

## Testing Decisions

Most of this feature is itself tests, so the question is what checks the checks. The workflow file is not tested: a job that silently runs nothing would be noticed only by a person. The commit hook has no test and is not run by CI. Of the scripts, one has a test. The guard tests are ordinary pytest tests and run in the `test` job. The cases are in the [test plan](../test-plan/dev-tooling-test-plan.md).

## Out of Scope

The scheduled check on the developer's machine, the installer scripts' behavior, the skill frontmatter rules, and GitHub's repository settings are covered where the [PRD](../prd/dev-tooling-prd.md#out-of-scope) says. A contributor guide is out of scope because none exists: `CONTRIBUTING.md` was added with the first workflow in commit `96b5e46` and deleted in commit `788ae8a`.

## Further Notes

The core CLI PRD and the parent PRD name Python 3.10 as the minimum; `pyproject.toml` at `aee499f` requires 3.11 or later, and CI tests 3.11. The parent design's third shared rule lists where session content is sent to a provider; the two scripts in DSGN-F are not in that list.

## Alternatives Considered

Running the shell tests only by hand was the state before commit `543c7c2`, and nine of sixteen tests had been failing unnoticed; it was replaced by the `bats` job (ARD-E). Leaving ruff's version open was rejected so that a new release cannot fail an unchanged repository (ARD-F). Leaving skills out of the reference check was the first choice and was reversed (skill commands ARD-E). Turning the commit hook on in the main clone was proposed and put off (ARD-G). For the other decisions the commits name no alternative.

## Drawbacks

The suite is green on a clean machine partly because it skips there, so the tests that need a key, mem0, or the-super-lab run only on the author's machine and are never seen in CI. Isolation is a list of fixtures, so a new file that the code writes under the home folder is unprotected until someone adds a fixture. The guard tests encode yesterday's mistakes and say nothing about tomorrow's. The scripts sit in the repository looking equally current, and most are not.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A change passes on the author's machine only | The `test` and `wheel-smoke` jobs run on a clean machine (DSGN-A) |
| A test damages the developer's real setup | Fixtures redirect the known files; the home folder as a whole is not replaced (QUES-G) |
| A new release of a tool fails an unchanged repository | Ruff is fixed; the shellcheck action is not, and a newer shellcheck did raise a new finding (commit `99ffc81`, QUES-I) |
| A skill's text changes without a version change | Not mitigated: the hook is off (QUES-A) |
| Someone runs `seed_dashboard.py` to try the dashboard and loses the session history | Not mitigated (QUES-C) |
| A script sends transcripts to a provider without the user expecting it | Documented in DSGN-F; the scripts need a key in the environment to send anything (QUES-D) |
| An agent believes it met "lint and format" when only lint exists | Not mitigated (QUES-H) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | The commit hook is in the repository and nothing turns it on. Turn it on for the main clone, replace it with a check in CI, or delete it? | The research note of 2026-12-05 leaves it to the owner, because turning it on affects every session that shares the clone. Skill commands QUES-D is the same gap seen from the skill side. | cicidi | no |
| QUES-B | The hook exits 1 with no message when a staged `SKILL.md` is deleted or has no `version:` line, reads the working file instead of the staged content, and has a skip test that never skips. Fix these before any decision on QUES-A? | Found by the review of 2026-12-05 in a throwaway repository and confirmed by reading `.githooks/pre-commit` at `aee499f`. The note says they must be fixed before the hook is turned on. | cicidi | no |
| QUES-C | `scripts/seed_dashboard.py` deletes every row of eight tables in the real analytics database, with no question and no copy, and then inserts invented data. Make it refuse the default database, take a backup first, or delete the script? | Read from `scripts/seed_dashboard.py`, lines 482 to 489 and 540, at `aee499f`; not run. The session history it deletes cannot be rebuilt except by importing the transcripts again, and summaries and cards are lost. | cicidi | yes |
| QUES-D | `scripts/decision_extractor.py` sends session transcripts to DeepSeek and `scripts/gap_filler.py` sends extracted decisions, and no specification listed either. Keep them as documented tools, move them out of this repository, or delete them? | Documented in DSGN-F at `aee499f`. Nothing calls them, and both write into a docs layout that no longer exists. The parent design's list of provider calls does not include them. | cicidi | no |
| QUES-E | `scripts/migrate_frontmatter.py` rewrites every bundle skill unless `--dry-run` is given, and would drop keys the schema does not name. Its work was done in commit `3c04eda`. Delete it? | Read from the script at `aee499f`; what a run would change today is inference, because it was not run. | cicidi | no |
| QUES-F | Eight scripts have no caller, and three of them no longer fit the current repository. Which are kept, which move to another repository, and which are deleted? `migrate_features.py` says to remove it after version 0.2.0. | Listed in DSGN-F. The package is at version 0.1.0. | cicidi | no |
| QUES-G | Two tests read the developer's real home folder: the import pass in `test_coverage_sweep.py` and the availability probes in `tests/memory/test_memory_integration.py`. The header of `tests/conftest.py` forbids that. Give every test a temporary home folder? | Found by reading at `aee499f`; other cases may exist. The six redirects in `tests/python/conftest.py` do not apply to `tests/memory/` or `tests/analytics/`. The general question is core-cli QUES-X. | cicidi | no |
| QUES-H | `CLAUDE.md` says code must pass lint and format checks before commit. There is no format check and no ruff configuration. Add `ruff format --check`, or change the sentence? | Found at `aee499f`. Nothing runs at commit time at all. | cicidi | no |
| QUES-I | The shellcheck action is taken from its `master` branch, while ruff is fixed for the stated reason that a new release must not fail the repository. Fix the action's version too? | A newer shellcheck raised a new finding that had to be fixed in commit `99ffc81`. | cicidi | no |
| QUES-J | In CI the tests that need a key, mem0, or the-super-lab are always skipped, and nothing reports which requirements therefore go unchecked. Is that accepted, or should CI get a the-super-lab checkout and a report of skipped tests? | Stated in DSGN-A and DSGN-B. The skill commands test plan lists the cases this leaves unverified. | cicidi | no |
| QUES-K | Do PRD-H of the parent PRD and the backup rule of the parent design apply to scripts in `scripts/`, which are not installed commands? | UNKNOWN. This document applies them as PRD-H and records the two scripts that would not meet them (QUES-C, QUES-D). | cicidi | no |

## Reversibility

The workflow, the lint job, a guard test, and a fixture are files under version control; removing one is a revert. Turning the commit hook on is one Git setting per clone and is undone by unsetting it. What the scripts do is not all reversible: rows deleted by `seed_dashboard.py` and transcripts sent by `decision_extractor.py` cannot be taken back, and the Obsidian export deletes its own sessions folder before writing it again.

## Terms

| Term | Meaning |
|---|---|
| Continuous integration (CI) | Checks that a hosting service runs automatically on each change; here, GitHub Actions |
| Workflow, job | A workflow is one file of CI instructions; a job is one independent part of it that runs on its own machine |
| Lint | A check that reads code without running it and reports likely mistakes; here, the tool ruff |
| Wheel | The installable package file that Python's build tools produce |
| bats | A test runner for shell scripts; its test files end in `.bats` |
| shellcheck | A lint tool for shell scripts |
| Marker | A label on a pytest test that lets a run select or exclude it |
| Fixture | A piece of setup that pytest runs around a test, for example to point a file path at a temporary folder |
| Guard test | A test that reads the repository itself and fails when a known kind of silent mistake is present |
| Commit hook | A script Git runs before it records a commit; it can refuse the commit |
| Smoke test | A test that only proves a code path runs without an error |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the repository at `aee499f`; gaps recorded as QUES-A to QUES-K (ARD-H) |
