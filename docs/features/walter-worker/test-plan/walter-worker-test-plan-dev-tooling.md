---
feature: walter-worker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker — Test Plan: developer tooling

This is a part of the [parent test plan](walter-worker-test-plan.md), which ends at TST-I. It tests the [PRD part on developer tooling](../prd/walter-worker-prd-dev-tooling.md). Test files without a folder are in `tests/python/`. "Pass 2026-12-25" means that the case was run that day on Linux at `07fe388`. The CI jobs were looked at on 2026-12-26, in the checks of pull request 205 (TST-J).

## Test Cases

| ID | Covers | Case | How it runs | Result |
|---|---|---|---|---|
| **TST-J** | PRD-J | A pull request reports its required checks. A new run cancels unfinished runs for that PR. Runs for separate PRs and pushes to `master` can finish independently. | `test_ci_workflow.py` checks the workflow policy. In GitHub Actions, inspect two runs for one PR, a run for a different PR, and two pushes to `master`. | checks observed 2026-12-26 (pull request 205); live concurrency check pending |
| **TST-K** | PRD-J | The shell tests of the uninstall script, the hooks and the OpenCode plugin pass | `bats tests/setup/ tests/hooks/`, 91 tests | pass 2026-12-25 |
| **TST-CO** | PRD-J | The test files that once failed on a Mac pass there, and each skipped test names its reason | CI job `macos`, after a push to `master` | pass 2026-12-28 on Apple Silicon, macOS 26 (run 52446214546 at `b9883133`): 233 passed, 4 skipped, each with its reason, and 19 of 19 in bats. On Intel, where the job runs now: not run |
| **TST-L** | PRD-K | With only the `test` extra and no key, the suite has no failure | CI job `test`. By hand: the whole suite apart from `test_llm.py`, with `-m "not real"`, no keys and a temporary home folder | pass 2026-12-26: by hand without `tests/browser`, without keys and started with an empty home folder: 3,023 passed, 33 skipped, none failed |
| **TST-M** | PRD-K | A test that needs a key has the marker `real`, so that `-m "not real"` leaves it out | by hand: read the tests that check for a key | pass 2026-12-26: `TestExtractAndStore` and `TestReconcile` in `test_engine.py` and `TestSDKSubagent` got the marker; a test without it sees no key (TST-X) |
| **TST-N** | PRD-L | After the suite has run with an empty temporary home folder, that folder is still empty | CI job `test`, which fails when something is left; `test_no_harm.py` `test_each_test_has_an_empty_home_folder_of_its_own`; by hand with an empty home folder | pass 2026-12-26 |
| **TST-O** | PRD-M | `ruff check src tests` reports nothing with ruff 0.15.21 | CI job `lint` | pass 2026-12-26 |
| **TST-P** | PRD-N | Each mistake in the table of DSGN-H makes a test fail | the tests named in DSGN-H, on the repository as it is; the mistakes were not made again | pass 2026-12-25 |
| **TST-Q** | core-cli PRD-V | A changed skill without a new version is refused with a message; a new skill and a new version pass; a deleted skill passes; an unstaged version does not count | `test_skill_versions.py`, in a throwaway repository | pass 2026-12-26 |
| **TST-R** | PRD-O | The Qdrant migration copies every vector with its data, and a second run adds what is new and keeps what only the server has | `test_migrate_mem0_to_qdrant_server.py` `test_copies_every_point_with_vectors_and_payload`, `test_rerun_adds_new_local_points_and_keeps_server_only_ones`; both skip without `qdrant_client`, which the `test` extra does not hold | not run |
| **TST-S** | PRD-O | Every file in `scripts/` is listed in DSGN-J with its purpose and caller | by hand | pass 2026-12-26, five files |
| **TST-T** | PRD-P | The scripts that ask a model ask only the one the settings allow | no script asks a model since 2026-12-26; also TST-H of [install-and-uninstall](../../install-and-uninstall/test-plan/install-and-uninstall-test-plan.md) | pass 2026-12-25 |
| **TST-U** | PRD-P | `seed_dashboard.py` refuses to empty the database in use, also when `WW_ANALYTICS_DB` names it | `test_no_harm.py` `test_the_seed_script_refuses_the_database_in_use`, `test_the_seed_script_refuses_the_database_the_settings_file_names`, `test_the_seed_script_fills_a_database_named_for_it`, in a temporary home folder | pass 2026-12-26 |
| **TST-W** | PRD-W | No file names a personal folder or an address | by hand: `git grep` for the home folder and the mail address | pass 2026-12-26 |
| **TST-AF** | PRD-Y, PRD-Z | The README has the rows of the feature list; every area has a feature in it; every feature has a picture, and the script can draw each one; nothing private is on a picture | `test_feature_list.py`; the last part by hand: look at every changed picture | pass 2026-12-27 |

## Test Execution Order

Lint first, because it is the fastest, then pytest, then `bats`. A plain run holds no key ([DSGN-F](../design/walter-worker-design-dev-tooling.md)); the tests that ask a model run with `-m real` and cost money.

## Expected Pass Threshold

Every case must pass. A skipped test counts as not run.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-J | TST-J, TST-K, TST-CO |
| PRD-K | TST-L, TST-M; TST-X of the [entry file](walter-worker-test-plan.md) |
| PRD-L | TST-N |
| PRD-M | TST-O |
| PRD-N | TST-P |
| PRD-O | TST-R, TST-S |
| PRD-P | TST-T, TST-U |
| PRD-W | TST-W |
| PRD-Y, PRD-Z | TST-AF |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | TST-J to TST-U |
| 0.2 | 2026-12-26 | TST-W added, with the traceability of PRD-W |
| 0.3 | 2026-12-26 | TST-M and TST-U pass; the execution order without the command that avoided the keys (IMPL-H) |
| 0.4 | 2026-12-26 | TST-L, TST-N, TST-O and TST-Q pass; TST-T without the scripts that are gone (IMPL-I) |
| 0.5 | 2026-12-26 | TST-J passes |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.2 | 2026-12-27 | The introduction says when TST-J was looked at; TST-U: the script always refuses the database in use (DSGN-J) |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-27 | TST-AF added |
| 0.8.0 | 2026-12-28 | TST-CO added |
| 0.8.1 | 2026-12-28 | TST-CO passes on Apple Silicon |
| 0.8.2 | 2027-01-02 | TST-J: verify pull request cancellation and independent pushes (#482) |
