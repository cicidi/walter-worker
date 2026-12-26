---
feature: walter-worker
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker — Implementation Plan, part 02 (developer tooling)

This is a part of the [implementation plan](walter-worker-impl-plan.md). It records the work that built the [design part on developer tooling](../design/walter-worker-design-dev-tooling.md). The entry file is a history of the project up to 2026-07-25 and has no task ids, so they start here at IMPL-A.

## Global Constraints

A check gives the same result on a clean machine as on the author's. A test that needs a key, an optional package or another repository skips without it. No test changes the developer's real home folder.

## Acceptance Criteria

The six jobs report success on a pull request, and `seed_dashboard.py` cannot empty the database in use (QUES-D of the [design](../design/walter-worker-design.md#open-questions), built by IMPL-H).

## Execution order

IMPL-C came first and gave the other checks a place to run. IMPL-A made its test job able to pass. The rest came in any order.

## IMPL-A — A suite that passes on a clean machine

**Status:** done 2026-09-25 (commits `f2086ae`, `663d189`, `f437a10`)

The `test` extra gets what loading the suite needs, and tests that need something optional skip without it (DSGN-F).

**Depends on:** IMPL-C
**Blocks:** nothing
**Done when:** TST-L passes.

## IMPL-B — Tests kept away from real data

**Status:** done 2026-12-25 (commits `c924024`, `67434cf`, `3bb302a`, `8915f6d`; QUES-F was left to IMPL-I)

Fixtures replace the paths of the developer's own files (DSGN-F).

**Depends on:** nothing
**Blocks:** nothing
**Done when:** TST-N passes.

## IMPL-C — The workflow

**Status:** done 2026-07-07 (commit `96b5e46`); the job `browser` was added 2026-12-13 (commit `89daae0`), macOS 2026-12-16 (commit `45d7045`)

The Python tests, the build of the package and the shell lint run on every pull request (DSGN-E).

**Depends on:** nothing
**Blocks:** IMPL-A, IMPL-D, IMPL-E
**Done when:** TST-J passes.

## IMPL-D — Lint job

**Status:** done 2026-12-05 (PR #51, commit `78f0335`)

`ruff check src tests` runs with a fixed version, after 73 findings in the tests were cleared (DSGN-G).

**Depends on:** IMPL-C
**Blocks:** nothing
**Done when:** TST-O passes.

## IMPL-E — Shell tests in CI

**Status:** done 2026-09-25 (commits `543c7c2`, `84458f9`)

The `bats` files run as a job, and the hooks get their first tests (DSGN-E).

**Depends on:** IMPL-C
**Blocks:** nothing
**Done when:** TST-K passes.

## IMPL-F — Guard tests

**Status:** done 2026-09-25 (commits `d64f86e`, `99c6442`, `6da17ab`)

`test_reference_integrity.py` and `test_repo_hygiene.py` (DSGN-H).

**Depends on:** nothing
**Blocks:** nothing
**Done when:** TST-P passes.

## IMPL-G — The commit hook and the scripts

**Status:** done 2026-11-25 (hook: commit `758fdd8`; last script added: PR #28, commit `8ddabcf`)

The files are in the repository as DSGN-I and DSGN-J describe them. Installing the hook is not part of this task.

**Depends on:** nothing
**Blocks:** nothing
**Done when:** TST-Q, TST-R and TST-S pass. TST-Q passes since IMPL-I.

## IMPL-H — Tests and a script that cannot do harm

`scripts/seed_dashboard.py` refuses the default database. A plain test run holds no key and sends nothing.

Depends on: nothing. Blocks: IMPL-I.

Files: `scripts/seed_dashboard.py`, `tests/conftest.py`, `pyproject.toml`; the markers in `tests/python/test_engine.py` and `tests/memory/test_subagent_memory.py`; `tests/python/test_no_harm.py`

Verify: TST-X passes.

Status: done 2026-12-26 (PR #188)

## IMPL-I — The tools of the repository

QUES-C and QUES-E to QUES-H: the commit hook says why it refuses and reads the staged file, CI makes the same check, every test has a home folder of its own, the shellcheck action has a fixed version, three scripts without a use go, and `CLAUDE.md` asks only for the check that exists.

Depends on: IMPL-H. Blocks: nothing.

Files: `.githooks/pre-commit`, `.github/workflows/ci.yml`, `tests/conftest.py`, `tests/python/test_skill_versions.py`, `tests/python/test_no_harm.py`, `scripts/`, `CLAUDE.md`

Verify: TST-Y passes.

Status: done 2026-12-26 (PR #200)

## IMPL-J — The name `ww`

The first two steps of design DSGN-B: every text says `ww`, and what is installed runs it. `ww migrate names` changes what an earlier version installed; the installer runs it after each build.

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/migrate.py`, `src/coworker/installer.py`, `src/coworker/service.py`, `src/coworker/tmux/tmux.conf`, `src/coworker/analytics/lookups.py`, `hooks/`, `skills/`, `README.md`, the specifications

Verify: TST-V and TST-Z pass.

Status: done 2026-12-26 (PR #205)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | IMPL-A to IMPL-G, a record of work that was already done |
| 0.2 | 2026-12-26 | IMPL-H added |
| 0.3 | 2026-12-26 | IMPL-I added |
| 0.4 | 2026-12-26 | IMPL-H done; the acceptance criteria no longer wait for QUES-D |
| 0.5 | 2026-12-26 | IMPL-I done |
| 0.6 | 2026-12-26 | IMPL-J added and done |
