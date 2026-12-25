---
feature: dev-tooling
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Dev Tooling — Implementation Plan

This plan was written after the tooling shipped. Each task records a unit of work that exists at commit `aee499f`, what it depends on, what it blocks, and what proves it. Behavior is defined in the [design](../design/dev-tooling-design.md).

Most tasks here are checks, so a task's proof is often not a pytest test. Where the proof is a CI job, the Verify line names the job and what it must report; where nothing proves a task, the line says so.

## Global Constraints

Every check must give the same result on a clean machine as on the author's: no check may depend on an API key, an optional package outside the `test` extra, or a file in the developer's home folder. A test that needs one of those skips. No test may read or change the real `~/.claude` or `~/.coworker`. The tooling at `aee499f` does not meet every requirement; the exceptions are open questions in the [design](../design/dev-tooling-design.md#open-questions).

## Acceptance Criteria

One open question is blocking: QUES-C, a script that deletes the real analytics database's rows without asking. The feature is done when the tasks below are done, the five CI jobs report success on a pull request, QUES-C is fixed or explicitly accepted by the owner, and each remaining open question is fixed or accepted.

## Execution order

IMPL-A first, because every other check needs the suite to be collectable on a clean machine. IMPL-B depends on IMPL-A and makes the suite safe to run. IMPL-C, the workflow, depends on IMPL-A. IMPL-D, IMPL-E, and IMPL-F each add one job or one group of tests to what IMPL-C runs and can proceed in parallel. IMPL-G and IMPL-H depend on nothing.

## IMPL-A — A suite that passes on a clean machine

Give the `test` extra what collecting the suite needs, register the three markers, and make each test that needs a key, an optional package, or the-super-lab skip when it is absent (DSGN-B). Depends on: nothing. Blocks: IMPL-B and IMPL-C.

Verify: the CI job `test` reports no failure and no error on a machine without keys; no pytest test asserts this directly.

## IMPL-B — Tests kept away from real data

Add the temporary-home installer fixture and the fixtures that redirect the project catalog, the analytics database, the backup folder, the rules file, the record of managed MCP servers, and the notes refresh (DSGN-B). Depends on: IMPL-A. Blocks: nothing.

Verify: `tests/analytics/test_install.py` `test_install_always_installs_the_core_init_skill` passes through the fixture `installed_home`. No test proves that the suite leaves the real home folder untouched (QUES-G).

## IMPL-C — The workflow

Run the Python tests and the wheel check on every pull request and every push to `master` (DSGN-A). Depends on: IMPL-A. Blocks: IMPL-D, IMPL-E, and IMPL-F.

Verify: the CI jobs `test` and `wheel-smoke` report success on a pull request; the workflow file itself has no test.

## IMPL-D — Lint job

Run `ruff check src tests` with a fixed ruff version as its own job (DSGN-C). Depends on: IMPL-C. Blocks: nothing.

Verify: the CI job `lint` reports success. `tests/python/test_cli_check.py` `test_test_run_records_counts_and_never_the_output` covers the same command as run by the health check.

## IMPL-E — Shell lint and shell tests

Run shellcheck over the shell scripts, and run the bats files for the installer and the hooks (DSGN-A). Depends on: IMPL-C. Blocks: nothing.

Verify: the CI jobs `shellcheck` and `bats` report success; `bats tests/setup/ tests/hooks/` reports 108 tests on a machine with `bats` and `bun`.

## IMPL-F — Guard tests

Add the repository hygiene tests, the reference tests, and the smoke tests (DSGN-D). Depends on: IMPL-C. Blocks: nothing.

Verify: `tests/python/test_repo_hygiene.py` `test_no_tracked_file_lives_under_a_raw_directory`, `test_the_two_scripts_agree_on_which_hooks_are_ours`, and `test_every_file_a_hook_writes_is_one_an_importer_reads` pass; `tests/python/test_reference_integrity.py` `test_all_script_skill_refs_resolve_in_cli` passes; `tests/python/test_coverage_sweep.py` `test_idempotent_injection` passes.

## IMPL-G — Commit hook for skill versions

Keep `.githooks/pre-commit` in the repository (DSGN-E). Turning it on is not part of this task and is QUES-A. Depends on: nothing. Blocks: nothing.

Verify: nothing runs the hook; the CI job `shellcheck` reports no finding in it, which proves only that it is well-formed shell.

## IMPL-H — Scripts

Keep the ten files in `scripts/` as the design lists them (DSGN-F). Depends on: nothing. Blocks: nothing.

Verify: `tests/python/test_migrate_mem0_to_qdrant_server.py` passes for the Qdrant migration. The other nine scripts have no test.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created as a record of shipped work at `aee499f`, with Verify lines (ARD-H) |
