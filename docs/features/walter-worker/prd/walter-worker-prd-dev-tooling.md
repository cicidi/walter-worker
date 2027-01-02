---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker — PRD: developer tooling

This is a part of the [parent PRD](walter-worker-prd.md), which ends at PRD-I. It says what must hold for the repository's own checks, tests and scripts. The behavior, with its gaps, is in the [design part](../design/walter-worker-design-dev-tooling.md), which also explains the terms.

## Overview

Developer tooling is everything in the repository that checks or supports the code and is not part of the installed product: the checks GitHub runs on every pull request, the test suite, the lint check, the commit hook, and the files in `scripts/`. Several of the scripts change, delete or send user data.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| A change is checked before it reaches `master` | Every pull request reports a result for each of the six jobs |
| A red test means that the code is wrong | The suite passes on a machine with only the `test` extra, no provider key, and no checkout of the-super-lab |
| Tests are safe to run | A run reads and changes nothing in the developer's real `~/.claude` and `~/.ww` |
| A script holds no surprise | The design says for each file in `scripts/` what it reads, writes, deletes and sends |

## User Stories

- As a contributor on a fresh machine, I want the tests to pass without keys or optional packages, so that a failure tells me something about the code.
- As a developer who uses walter-worker every day, I want to run the tests without them touching my own settings and sessions.
- As a maintainer, I want to know what a script does before I run it, so that I do not delete data or send transcripts by accident.
- As an AI agent working in the repository, I want each rule I am told to follow to match a check that exists, so that I can tell whether I met it.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-J** | Every pull request and every push to `master` runs these checks on clean Linux machines: the Python tests and the shell tests, the dashboard's pages in a real browser, the lint check, a build and install of the package, and a lint of the shell scripts. A new run for a pull request cancels unfinished runs for that same request. Every push to `master` keeps its own run. The tests are run on the system the work is done on: on Linux for work done on Linux, on the Mac for work done on a Mac. No pull request waits for the other system. After a push to `master`, the test files that once failed on a Mac because of the tests also run on one (ARD-AG). |
| **PRD-K** | The Python tests pass on a machine that has only the `test` extra, no provider key, and no checkout of the-super-lab. A test that needs one of those skips when it is absent, and has a marker by which it can be selected or left out. |
| **PRD-L** | No test reads or changes the developer's real `~/.claude` or `~/.ww`: each test has a home folder of its own. Only a run that asks for the tests of real services uses the real one. |
| **PRD-M** | Code passes the lint check before it is committed. The versions of the lint tools are fixed, so that a new release of the tool cannot fail an unchanged repository. |
| **PRD-N** | A mistake that once shipped without any error gets a test that fails when it is made again. |
| **PRD-O** | Each file in `scripts/` has a stated purpose, stated inputs and outputs, and a stated caller. A script that nothing calls, or that no longer fits the repository, is named as such. |
| **PRD-P** | A script that sends data to another machine is documented with what it sends and where. A script that deletes or overwrites the user's data does so only when the user asked for exactly that. |
| **PRD-W** | The public repository holds no path of a personal folder and no other personal data of the user. |

PRD-L is the rule at the top of `tests/conftest.py`, PRD-M is from the repository's `CLAUDE.md` and the comment on the lint job, and PRD-P applies PRD-H and the backup rule in DSGN-B of the parent to scripts.

## Out of Scope

- `ww check` and the scheduled test run: [install-and-uninstall design](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-G.
- The rule that a changed skill gets a new version: [core-cli](../../core-cli/prd/core-cli-prd-skills.md) PRD-V. How the commit hook works is in this part's design.
- What a test asserts about a product feature: the test plan of that feature.
- Settings of the GitHub repository, such as which checks a merge requires. They are not stored in the repository.

## Resources Needed

GitHub Actions; Python 3.11 with pytest; ruff 0.15.21; `bats` and `shellcheck` for shell scripts; `bun` for the tests of the OpenCode plugin; Playwright with Chromium for the browser tests.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | PRD-J to PRD-P, checked against the repository at `07fe388` |
| 0.2 | 2026-12-26 | PRD-J: tests run on the system the work is done on (ARD-N) |
| 0.3 | 2026-12-26 | PRD-W added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.4 | 2026-12-26 | PRD-L: a home folder for each test (QUES-F). PRD-M: no format check (QUES-G) |
| 0.5.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.6.0 | 2026-12-28 | PRD-J: a few test files run on a Mac after a push to `master` (ARD-AG) |
| 0.6.1 | 2027-01-02 | PRD-J: cancel superseded pull request runs (#482) |
