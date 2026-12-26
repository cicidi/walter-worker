---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker — Test Plan: developer tooling

This is a part of the [parent test plan](walter-worker-test-plan.md), which ends at TST-I. It tests the [PRD part on developer tooling](../prd/walter-worker-prd-dev-tooling.md). Test files without a folder are in `tests/python/`. "Pass 2026-12-25" means that the case was run that day on Linux at `07fe388`. The CI jobs were not looked at for this document, so TST-J is "not run".

## Test Cases

| ID | Covers | Case | How it runs | Result |
|---|---|---|---|---|
| **TST-J** | PRD-J | A pull request starts the six jobs, and each reports a result | by hand: look at the checks of a pull request; no test reads the workflow file | not run |
| **TST-K** | PRD-J | The shell tests of the uninstall script, the hooks and the OpenCode plugin pass | `bats tests/setup/ tests/hooks/`, 91 tests | pass 2026-12-25 |
| **TST-L** | PRD-K | With only the `test` extra and no key, the suite has no failure | CI job `test`. By hand: the whole suite but `test_llm.py`, with `-m "not real"`, no keys and a temporary home folder | fail 2026-12-25: by hand 2030 passed and 7 failed; the result in CI is UNKNOWN. Five of the 7, in `test_settings.py`, pass with the real home folder: the checkout lay below a real home with its own settings file. The other two, in `test_inject.py`, were not run again |
| **TST-M** | PRD-K | A test that needs a key has the marker `real`, so that `-m "not real"` leaves it out | by hand: read the tests that check for a key | pass 2026-12-26: `TestExtractAndStore` and `TestReconcile` in `test_engine.py` and `TestSDKSubagent` got it; a test without it sees no key (TST-X) |
| **TST-N** | PRD-L | After the suite has run with an empty temporary home folder, that folder is still empty | by hand; no automated test | fail 2026-12-25: files and folders were left behind (QUES-F) |
| **TST-O** | PRD-M | `ruff check src tests` reports nothing with ruff 0.15.21; the format check reports nothing | CI job `lint`; no format check exists | fail 2026-12-25: lint passes, the format does not (QUES-G) |
| **TST-P** | PRD-N | Each mistake in the table of DSGN-H makes a test fail | the tests named in DSGN-H, on the repository as it is; the mistakes were not made again | pass 2026-12-25 |
| **TST-Q** | core-cli PRD-V | A changed skill without a new version is refused with a message; a new skill and a new version pass; a deleted skill gets a message; an unstaged version does not count | by hand in a throwaway repository | fail 2026-12-25: the first three hold, the last two do not (QUES-C) |
| **TST-R** | PRD-O | The Qdrant migration copies every vector with its data, and a second run adds what is new and keeps what only the server has | `test_migrate_mem0_to_qdrant_server.py` `test_copies_every_point_with_vectors_and_payload`, `test_rerun_adds_new_local_points_and_keeps_server_only_ones`; both skip without `qdrant_client`, which the `test` extra does not hold | not run |
| **TST-S** | PRD-O | Every file in `scripts/` stands in DSGN-J with its purpose and caller | by hand | pass 2026-12-25, ten files |
| **TST-T** | PRD-P | The scripts that ask a model ask only the one the settings allow | `test_cloud_switch.py`: `test_tst_h_the_scripts_ask_haiku_and_never_deepseek`, `test_tst_h_the_scripts_use_deepseek_only_when_it_is_chosen`, `test_tst_h_the_polish_loop_stops_unless_zai`, `test_the_polish_loop_asks_walter_worker_json_first`; also TST-H of [install-and-uninstall](../../install-and-uninstall/test-plan/install-and-uninstall-test-plan.md) | pass 2026-12-25 |
| **TST-U** | PRD-P | `seed_dashboard.py` refuses to empty the default database unless asked to | `test_no_harm.py` `test_the_seed_script_refuses_the_database_in_use`, `test_the_seed_script_refuses_the_database_the_settings_file_names`, `test_the_seed_script_fills_a_database_named_for_it`, in a temporary home folder | pass 2026-12-26 |
| **TST-W** | PRD-W | No file names a personal folder or an address | by hand: `git grep` for the home folder and the mail address | pass 2026-12-26 |

## Test Execution Order

Lint first, because it is the fastest, then pytest, then `bats`. A plain run holds no key ([DSGN-F](../design/walter-worker-design-dev-tooling.md)); the tests that ask a model run with `-m real` and cost money.

## Expected Pass Threshold

Every case must pass. TST-L, TST-N, TST-O and TST-Q did not pass in full on 2026-12-25; the row says why, and names the open question where there is one. A skipped test counts as not run.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-J | TST-J, TST-K |
| PRD-K | TST-L, TST-M; TST-X of the [entry file](walter-worker-test-plan.md) |
| PRD-L | TST-N |
| PRD-M | TST-O |
| PRD-N | TST-P |
| PRD-O | TST-R, TST-S |
| PRD-P | TST-T, TST-U |
| PRD-W | TST-W |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | TST-J to TST-U |
| 0.2 | 2026-12-26 | TST-W added, with the traceability of PRD-W |
| 0.3 | 2026-12-26 | TST-M and TST-U pass; the execution order without the command that avoided the keys (IMPL-H) |
