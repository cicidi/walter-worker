---
feature: dev-tooling
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Dev Tooling — PRD

## Overview

Dev tooling is everything in the walter-worker repository that checks or supports the code without being part of the installed product: the automated checks that GitHub runs on every pull request (continuous integration, CI for short), the layout and rules of the test suite, the lint check, a small set of guard tests that exist to stop a past mistake from coming back, a commit hook kept in the repository, and the helper scripts under `scripts/`.

None of this had a specification. That matters for two reasons. The first is that a contributor, human or AI agent, cannot tell which checks are promises and which are accidents: for example, whether a test may read the developer's real home folder, or whether the commit hook in the repository is supposed to be active. The second is that several scripts in `scripts/` change or send user data, and nothing said which of them are still in use.

This document states what the tooling must do. The [design](../design/dev-tooling-design.md) states how it behaves today, including where the repository does not meet a requirement. Facts were checked against the repository at commit `aee499f`. Terms are in the [parent glossary](../../../design/walter-worker-design.md#glossary) and in the design's Terms table.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A change is checked before it reaches `master` | Every pull request and every push to `master` runs the Python tests, the lint check, the packaging check, the shell lint, and the shell tests |
| The suite is green on any machine | A machine with only the `test` extra installed, no API key, and no the-super-lab checkout runs `python -m pytest tests/` with no failure and no error |
| Tests are safe to run | No test reads or changes the developer's real `~/.claude` or `~/.coworker` |
| A silent mistake happens once | Each mistake the guard tests were written for fails a test when it is made again |
| Scripts are known quantities | For every file in `scripts/`, the design states what it is for, what it reads, writes, and sends, and whether anything calls it |

## User Stories

As a contributor, I want every pull request checked the same way, so that a change that breaks the tests, the packaging, or an installer script is stopped before it is merged.

As a contributor on a fresh machine, I want the test suite to pass without API keys or optional packages, so that a red result always means the code is wrong.

As a developer who uses walter-worker every day, I want to run the tests without them touching my real configuration and session data, so that testing never costs me my own setup.

As a maintainer, I want to know what each script in `scripts/` does before I run it, so that I do not delete data or send transcripts to a provider by accident.

As an AI agent working in the repository, I want the rules I am told to follow, such as "lint before commit", to match a check that exists, so that I can tell whether I met them.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | Every pull request and every push to `master` runs five checks on a clean GitHub machine: the Python tests, the lint check, a build-and-install check of the package, a lint of the shell scripts, and the shell tests of the installer and the hooks. |
| **PRD-B** | The Python test suite passes on a machine that has only the `test` extra, no provider key, and no the-super-lab checkout. A test that needs one of those is skipped, not failed, and is marked so that it can be selected. |
| **PRD-C** | No test reads or writes the developer's real `~/.claude` or `~/.coworker`. A test that needs an installed walter-worker installs it into a temporary home folder. |
| **PRD-D** | Code passes the lint check and the format check before it is committed, and the lint tool's version is fixed so that a new release of the tool cannot fail an unchanged repository. |
| **PRD-E** | A mistake that once shipped without any error is covered by a guard test that fails when it is made again. The guard tests cover scratch files in the published tree, references to paths and commands that no longer exist, and facts that two files must agree on. |
| **PRD-F** | A commit that changes a bundle skill's text without changing its `version` is refused at commit time. |
| **PRD-G** | Every script in `scripts/` has a stated purpose, stated inputs and outputs, and a stated caller. A script that nothing calls and that no longer works against the current repository is identified as such. |
| **PRD-H** | A script that sends session content off the machine is documented with its destination and content, and a script that deletes or overwrites user data does so only on an explicit request. |

PRD-A comes from the workflow file `.github/workflows/ci.yml`. PRD-B comes from the README's Testing section and commit `f2086ae`. PRD-C comes from the header of `tests/conftest.py`: "No test may read the developer's real ~/.claude or ~/.coworker." PRD-D comes from the repository's `CLAUDE.md`, which says "Code must pass lint and format checks before commit", and from the comment on the lint job. PRD-E comes from the guard tests' own headers. PRD-F comes from the header of `.githooks/pre-commit` and is the tooling side of PRD-E in the [skill commands PRD](../../skill-commands/prd/skill-commands-prd.md). PRD-G is the documentation this backfill was asked to produce. PRD-H applies PRD-H of the [parent PRD](../../../prd/walter-worker-prd.md), and the second shared rule of the parent design, clause DSGN-B there, to scripts; whether those rules were meant to cover scripts is an open question in the design.

## Out of Scope

`coworker check` and its `--tests` mode, which run the lint check and the test suite on a schedule on the developer's machine: the [health check](../../health-check/prd/health-check-prd.md) feature. What the installer scripts do: [setup and deploy](../../setup-deploy/prd/setup-deploy-prd.md). What each test asserts about a product feature: that feature's test plan. The rules for a bundle skill's frontmatter: [skill commands](../../skill-commands/prd/skill-commands-prd.md). Branch protection and required checks in the GitHub repository's settings, which are not stored in the repository. Publishing the package: no release workflow exists at `aee499f`.

## Resources Needed

A GitHub repository with Actions enabled. Python 3.11, pytest, and ruff 0.15.21. `bats`, the test runner for shell scripts, and `shellcheck`, the shell lint tool. `bun`, the JavaScript runtime that the OpenCode plugin tests need. Git, for the commit hook.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the repository at `aee499f` (ARD-H) |
