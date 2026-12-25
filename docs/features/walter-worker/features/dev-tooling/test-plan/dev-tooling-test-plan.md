---
feature: dev-tooling
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Dev Tooling — Test Plan

Each case names the requirement from the [PRD](../prd/dev-tooling-prd.md) it covers and what implements it at commit `aee499f`. Nothing was run for this document. This feature is mostly checks, so for several cases the thing that proves the requirement is a CI job and not a pytest test; the last column says which. Pytest tests named without a folder are in `tests/python/`.

## Test Cases

| ID | Covers | Case | Pytest test or CI job |
|---|---|---|---|
| **TST-A** | PRD-A | A pull request starts the workflow and all five jobs report a result | The CI jobs `test`, `lint`, `wheel-smoke`, `shellcheck`, and `bats`; no test checks the workflow file |
| **TST-B** | PRD-A | The built package installs into a fresh environment and `coworker --help`, `coworker analytics create-db`, and `coworker status` run | CI job `wheel-smoke` |
| **TST-C** | PRD-A | The installer, updater, uninstaller, and each hook pass their shell tests | CI job `bats`: 72 tests in `tests/setup/` and 36 in `tests/hooks/` |
| **TST-D** | PRD-B | On a machine with only the `test` extra and no key, the suite reports no failure and no error | CI job `test`; no pytest test asserts it |
| **TST-E** | PRD-B | A test that needs mem0, a key, or the-super-lab is reported as skipped when that is absent, and the three markers are registered | No test yet; registration is in `pyproject.toml`, and commit `f437a10` verified it by hand |
| **TST-F** | PRD-C | A test that needs an installed walter-worker gets it from a temporary home folder | `tests/analytics/test_install.py` `test_install_always_installs_the_core_init_skill` and the other tests in that file, through the fixture `installed_home` |
| **TST-G** | PRD-C | After the whole suite has run, nothing under the real `~/.claude` or `~/.coworker` was read or changed | No test yet; two tests are known to read the real folders (QUES-G) |
| **TST-H** | PRD-D | `ruff check src tests` reports no finding with ruff 0.15.21 | CI job `lint`; `test_cli_check.py` `test_test_run_records_counts_and_never_the_output` covers the same command as the health check runs it |
| **TST-I** | PRD-D | Code that is not formatted is reported before commit | No check exists (QUES-H) |
| **TST-J** | PRD-E | No scratch file under a `raw/` folder is tracked, and the ignore rule exists | `test_repo_hygiene.py` `test_no_tracked_file_lives_under_a_raw_directory`, `test_raw_scratch_is_gitignored` |
| **TST-K** | PRD-E | No source file, default path, or bundle skill names a path that no longer exists | `test_repo_hygiene.py` `test_no_source_file_points_at_the_pre_migration_docs_layout`, `test_wrong_history_default_dir_holds_the_real_entries`, `test_no_shipped_skill_names_the_renamed_repo_as_a_path`, `test_the_self_evolving_docs_path_is_defined_once` |
| **TST-L** | PRD-E | Facts that two files hold agree: the list of hooks, the feature-name rule, and the file names hooks write and importers read | `test_repo_hygiene.py` `test_the_two_scripts_agree_on_which_hooks_are_ours`, `test_the_feature_name_rule_has_one_definition`, `test_every_file_a_hook_writes_is_one_an_importer_reads` |
| **TST-M** | PRD-E | No inline Python block in a shell script contains a character the shell acts on; every `coworker` command in a setup script or a skill's code block is real | `test_repo_hygiene.py` `test_no_bash_substitution_inside_python3_c_blocks`; `test_reference_integrity.py` `test_all_script_skill_refs_resolve_in_cli`, `test_all_skill_code_refs_resolve_in_cli` |
| **TST-N** | PRD-E | One import pass, the overview query on an empty database, and adding the block to `CLAUDE.md` run without an error | `test_coverage_sweep.py` `test_run_once_returns_expected_keys`, `test_query_overview_works_on_empty_db`, `test_idempotent_injection`, `test_injection_adds_block` |
| **TST-O** | PRD-F | A commit that changes a skill's text and not its version is refused with a message; a new skill and a version change pass; a deleted skill file gets a message | No test yet; the hook is not run by anything, and the deleted-file case fails today (QUES-A, QUES-B) |
| **TST-P** | PRD-G | The Qdrant migration copies every stored vector with its data, and a second run adds new ones and keeps the server's own | `test_migrate_mem0_to_qdrant_server.py` `test_copies_every_point_with_vectors_and_payload`, `test_rerun_adds_new_local_points_and_keeps_server_only_ones` |
| **TST-Q** | PRD-G | Every file in `scripts/` is listed in the design with its purpose and caller | No test yet; checked by hand against `scripts/` at `aee499f`, ten files |
| **TST-R** | PRD-H | `seed_dashboard.py` refuses to delete rows from the default analytics database without an explicit request | No test yet; fails today, because it deletes them at once (QUES-C) |
| **TST-S** | PRD-H | The requests `decision_extractor.py` and `gap_filler.py` send match the design's description | No test yet; read from the scripts, not run (QUES-D) |

Not covered today: the workflow file itself (TST-A), skipped-test reporting (TST-E), the real home folder after a run (TST-G), formatting (TST-I), the commit hook (TST-O), nine of the ten scripts (TST-Q, TST-R, TST-S). The open questions are in the [design](../design/dev-tooling-design.md#open-questions).

## Test Execution Order

Run the lint check first, because it is the fastest and needs nothing installed but ruff. Then run `python -m pytest tests/ -q`; within it the guard tests in `test_repo_hygiene.py` and `test_reference_integrity.py` need no setup and fail fast. Run `bats tests/setup/ tests/hooks/` after that, because it runs the installer many times and is the slowest. The wheel check is independent and can run at any point. In CI the five jobs run at the same time on separate machines, so no order applies there.

## Expected Pass Threshold

Every case with a test or a job must pass; the threshold is 100%, and a pull request with a failed job does not meet it. A skipped test counts as not run. TST-E, TST-G, TST-I, TST-O, TST-Q, TST-R, and TST-S have no test and no job, so PRD-F and PRD-H are not verified by automation at all, and PRD-B, PRD-C, PRD-D, and PRD-G are verified in part. TST-R and one case of TST-O would fail today if written as stated.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A, TST-B, TST-C |
| PRD-B | TST-D, TST-E |
| PRD-C | TST-F, TST-G |
| PRD-D | TST-H, TST-I |
| PRD-E | TST-J, TST-K, TST-L, TST-M, TST-N |
| PRD-F | TST-O |
| PRD-G | TST-P, TST-Q |
| PRD-H | TST-R, TST-S |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with one or more cases per requirement, mapped to the pytest tests and CI jobs at `aee499f`; unverified behavior listed (ARD-H) |
