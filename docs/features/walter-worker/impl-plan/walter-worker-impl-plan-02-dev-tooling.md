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

Of the tasks for the new name, IMPL-K comes first and alone. IMPL-L to IMPL-O run at the same time, then IMPL-P alone, then IMPL-Q. IMPL-K to IMPL-Q are one pull request, so no machine gets only some of them.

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

QUES-C and QUES-E to QUES-H: the commit hook says why it refuses and reads the staged file, CI makes the same check, every test has a home folder of its own, the shellcheck action has a fixed version, three scripts without a use are deleted, and `CLAUDE.md` asks only for the check that exists.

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

## IMPL-K — One place for the names

A module gives the folder and the variables, the new name first and the old one after it; a shell file does the same for the hooks (DSGN-L). The module also says which folder counts and where a project's folder is. Nothing else changes yet. The guard test is written with a list of the files that still name them; the files of each later task come off the list when it is accepted.

Depends on: nothing. Blocks: IMPL-L, IMPL-M, IMPL-N, IMPL-O.

Files: `src/coworker/places.py` (new), `src/coworker/analytics/hooks/places.sh` (new), `tests/python/test_places.py` (new), `tests/conftest.py`

While IMPL-L to IMPL-O run, only the lead edits the guard's list in `tests/python/test_places.py`, as each task is accepted.

Verify: TST-AA passes.

Status: done 2026-12-26 (commit `bebb7927`)

## IMPL-L — The hooks use it

A hook that makes the folder makes the link too. `feature_gate.py` reads a project's `.ww/` first.

Depends on: IMPL-K. Blocks: IMPL-P.

Files: `src/coworker/analytics/hooks/`, `hooks/`, `.opencode/coworker-analytics/session-end.ts`, `tests/hooks/`, the tests of the hooks in `tests/python/`

Verify: TST-AB passes, and the hook tests pass with either folder.

Status: done 2026-12-27 (commit `7b79f3b5`)

## IMPL-M — Analytics and both dashboards use it

Depends on: IMPL-K. Blocks: IMPL-P.

Files: `src/coworker/analytics/` without `hooks/`, `src/coworker/dashboard/`, `src/coworker/tui/`, their tests

Verify: TST-AB passes, and the tests of the dashboards pass.

Status: done 2026-12-27 (commits `4606e86d` to `b466b3d6`)

## IMPL-N — Memory, features and the other commands use it

`config.py` and `settings.py` read a project's `.ww/` first, in each folder on the way up. A child process gets both names of a variable.

Depends on: IMPL-K. Blocks: IMPL-P.

Files: `src/coworker/memory/`, `src/coworker/adapters/`, `src/coworker/autoworker/`, `src/coworker/templates/`, `src/coworker/tmux/`, the modules directly in `src/coworker/` that IMPL-O does not name, `scripts/`, their tests

Verify: TST-AB passes, and their tests pass.

Status: done 2026-12-27 (commits `01590c97` and `ad5ed6e1` to `cd6b4a0a`)

## IMPL-O — The move, the installer and the removal

`ww migrate names --folder` moves the folder and leaves the link. The installer, the services, the health check, the purge and the uninstall know both places (DSGN-L). The uninstall leaves the data. `ww check` names every stored use of an old name.

The swap is tried on ext4 too, in a temporary folder: the review ran it only on tmpfs. The real home folder is never moved by a test.

Depends on: IMPL-K. Blocks: IMPL-P, IMPL-S.

Files: `src/coworker/migrate.py`, `cli_migrate.py`, `installer.py`, `cli_self_install.py`, `service.py`, `cli_check.py`, `purge.py`, `cli_purge.py`, `backup.py`, `qdrant_steps.py` (all in `src/coworker/`), `setup/`, `tests/setup/`, their tests

Verify: TST-AC passes. TST-AD needs the hooks and commands of IMPL-L to IMPL-N, so it is run when all four are in.

Status: done 2026-12-27 (commits `7406e722` to `f8ac2af0`)

## IMPL-P — The package `ww`

`src/coworker` becomes `src/ww`, with the small package that points the old name to it. It touches nearly every file, so it runs alone. `on-user-prompt.sh` falls back to the source beside it, and the session hooks call `detach.py` by its path, so a new hook works with an older build.

Depends on: IMPL-L, IMPL-M, IMPL-N, IMPL-O. Blocks: IMPL-Q.

Files: `src/`, `tests/`, `hooks/`, `setup/`, `scripts/`, `pyproject.toml`, `.github/workflows/ci.yml`

Verify: TST-AE passes, and the whole suite passes.

Status: done 2026-12-27 (commits `167871e4` and `17af889e`)

## IMPL-Q — The texts

README, skills and specifications name the new folder, variables and package. The list of the guard test is empty except for the code that knows the old names on purpose.

Depends on: IMPL-P. Blocks: IMPL-R.

Files: `README.md`, `CLAUDE.md`, `web/README.md`, `CHANGELOG.md`, `coworker-blueprint.md`, `.gitignore`, `skills/`, `.claude-plugin/`, `docs/features/`, `tests/python/test_places.py`. What is history keeps the old name.

Verify: TST-AA passes with the short list, and the specification check reports no new finding.

Status: done 2026-12-27 (commits `fa3dce6a`, `860e7291`, `67afbff2`)

## IMPL-R — The command `coworker` goes

Step 4 of DSGN-B. It waits for the owner to say that the computer at work has steps 1 to 3 too. It is not handed out before that. The link, the package `coworker` and the variables `COWORKER_*` go with it when `ww check` finds no use of them on any machine of the owner (ARD-Q).

Depends on: IMPL-Q, IMPL-S. Blocks: nothing.

Files: `pyproject.toml`, `src/ww/installer.py`, `src/ww/cli.py`, their tests

Verify: a new installation has no `coworker`, and TST-V is changed to say so.

Status: todo

## IMPL-S — the-super-lab uses the new names

The skills spec-publish, spec-ticket, wayfinder and implement and the tools of the-super-lab call `ww` and read `~/.ww`, with the old path after it (ARD-Q). It is work in another repository, so the lead of this feature does not hand it out.

Depends on: IMPL-O. Blocks: IMPL-R.

Files: in the repository the-super-lab: `skills/`, `import-skills/`, `tools/`

Verify: its tests pass on a home folder with only `~/.ww`, and no skill or tool calls `coworker`.

Status: done 2026-12-27 ([the-super-lab#123](https://github.com/cicidi/the-super-lab/pull/123), commit `de7e1bc7`)

## IMPL-T — The feature list and its pictures

The list of PRD-Y in the specification and in the README, a script that draws the pictures, and a test that keeps them together.

Depends on: nothing. Blocks: nothing.

Files: `docs/features/walter-worker/prd/walter-worker-prd-feature-list.md`, `README.md`, `scripts/feature_pictures.py`, `scripts/seed_dashboard.py`, `pic/features/`, `tests/python/test_feature_list.py`

Verify: TST-AF passes.

Status: done 2026-12-27 (06699154, cicidi/walter-worker#253)

## IMPL-U — One file of rules for every agent

DSGN-M: `AGENTS.md` and the one line in `CLAUDE.md`, the private file for Codex at the start of a session, and the hint of `ww init`.

Depends on: nothing. Blocks: nothing.

Files: `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `hooks/hooks.json`, `src/ww/analytics/hooks/on-session-start.sh`, `src/ww/analytics/hooks/feature_gate.py`, `src/ww/cli.py`, `src/ww/dashboard/local_files.py`

Verify: TST-AG passes.

Status: done 2026-12-28 (cicidi/walter-worker#251)

## IMPL-V — The plugin inside OpenCode

DSGN-N: the plugin starts the hook scripts, and the start of a session is written for OpenCode.

Depends on: feature-system IMPL-X. Blocks: nothing.

Files: `.opencode/coworker-analytics/index.ts`, `.opencode/coworker-analytics/hook-scripts.ts`, `src/ww/analytics/hooks/common.sh`, `src/ww/analytics/hooks/on-session-start.sh`

Verify: TST-AH passes.

Status: done 2026-12-28 (54886121, 03032b36)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | IMPL-A to IMPL-G, a record of work that was already done |
| 0.2 | 2026-12-26 | IMPL-H added |
| 0.3 | 2026-12-26 | IMPL-I added |
| 0.4 | 2026-12-26 | IMPL-H done; the acceptance criteria no longer wait for QUES-D |
| 0.5 | 2026-12-26 | IMPL-I done |
| 0.6 | 2026-12-26 | IMPL-J added and done |
| 0.7 | 2026-12-26 | IMPL-K to IMPL-R added: steps 3 and 4 of the new name |
| 0.8 | 2026-12-26 | Files that no task named: IMPL-K, IMPL-L and IMPL-Q; who edits the guard's list |
| 0.9 | 2026-12-26 | IMPL-K to IMPL-R after the review of DSGN-L; IMPL-S added (ARD-Q) |
| 0.9.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.0 | 2026-12-27 | IMPL-T added and done |
| 0.11.0 | 2026-12-28 | IMPL-U added and done |
| 0.12.0 | 2026-12-28 | IMPL-V added |
| 0.12.1 | 2026-12-28 | IMPL-V is done |
