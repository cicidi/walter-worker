---
feature: dev-tooling
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Dev Tooling — Decision History

Decisions about the automated checks, the test suite's rules, the commit hook, and the scripts. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Only decisions that are in effect at commit `aee499f` are listed, and each names the commit or note that shows it. Where the evidence names no rejected option, the entry says UNKNOWN.

The decision to add a commit hook for skill versions is entry ARD-B of the [skill commands decision history](../../skill-commands/decision-history/skill-commands-decision-history.md). No decision about the scripts in `scripts/` was found, other than the commits that added them; the design lists them as they are.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-H | 2026-12-12 | This sub-feature is written from the repository at `aee499f`. It states what the checks, the hook, and the scripts do today and records gaps as Open Questions. `coworker check` stays in the health check feature. |
| ARD-G | 2026-12-05 | The commit hook is not turned on by the tooling. Turning it on is left to the owner, and its known defects are to be fixed first. |
| ARD-F | 2026-12-05 | The lint check is a CI job that runs `ruff check src tests` with ruff fixed at version 0.15.21. |
| ARD-E | 2026-09-25 | The shell tests of the installer and of the hooks run in CI as their own job. |
| ARD-D | 2026-09-25 | The test suite must pass on a machine that is not the author's. The `test` extra installs what collecting the suite needs, and a test that needs an optional package, a key, or an outside checkout skips. |
| ARD-C | 2026-07-07 | A mistake that shipped without an error is answered with a guard test that fails when it is made again, in addition to the fix. |
| ARD-B | 2026-07-07 | A test that needs an installed walter-worker runs the installer into a temporary home folder, without the network. |
| ARD-A | 2026-07-07 | GitHub runs the Python tests, a build-and-install check of the package, and a lint of the shell scripts on every pull request and every push to `master`. |

## Evidence Appendix

### ARD-H

The backfill of 2026-12-12 found no specification for the workflow, the test rules, the commit hook, or the scripts, and the parent decision ARD-B says a backfill states what exists today and records each gap as an Open Question. The scheduled test run, `coworker check --tests`, was being specified at the same time in the health check feature, so this feature links to it. Rejected: fixing the hook, the scripts, or the tests while documenting them, which a backfill does not do. Evidence: the backfill task brief of 2026-12-12 (session note); the [parent decision history](../../../decision-history/walter-worker-decision-history.md), entry ARD-B; `docs/features/walter-worker/features/health-check/design/health-check-design.md` in the working tree of 2026-12-12.

### ARD-G

A research note proposed running `git config core.hooksPath .githooks` in the main clone and adding one line to `CLAUDE.md`. Its recorded outcome is "not done: turning the hook on changes every session that shares the clone, so it waits for the user". The review attached to the note found that the hook exits 1 with no message when a `SKILL.md` is deleted or has no `version:` line, and that it reads the working file instead of the staged content; the note says "Those must be fixed before it is turned on." Rejected, for now: turning the hook on in the main clone. Whether the owner has decided since is UNKNOWN; at `aee499f` nothing in the repository turns it on. Evidence: `docs/features/walter-worker/research/2026-12-05-harness-loop-batch3.md` and `2026-12-05-harness-loop-batch3-advocate.md` at `aee499f`.

### ARD-F

`ruff check tests` reported 73 findings, which the commit brought to zero, and the commit added the job so that they cannot pile up again. The comment in the workflow gives the reason for the fixed version: "Pinned so that a new ruff release cannot turn master red." Two of the 73 were results that a test assigned and never checked. Rejected: an open ruff version, by that comment. Why no format check was added, and why no rule set was configured, is UNKNOWN. Evidence: walter-worker PR #51, commit `78f0335`; `.github/workflows/ci.yml` at `aee499f`; research `docs/features/walter-worker/research/2026-12-05-harness-loop-batch6.md`.

### ARD-E

`tests/setup/*.bats` was the only coverage of the installer's install modes, its `CLAUDE.md` handling, and its skill selection. pytest does not collect such files and no CI step ran them, so "nothing has run this suite", and nine of the sixteen tests had been failing on assertions about behavior that no longer existed. The commit repaired them and added the job. The hooks then had no test at all; the first test written for the Stop hook found two silent failures, and the job was extended to `tests/hooks/`. Rejected: running the shell tests by hand, which is how they went stale. Evidence: walter-worker commits `543c7c2` and `84458f9`. The `bun` step was added with the OpenCode plugin tests in commit `6afaf5b`.

### ARD-D

CI ran `pip install -e ".[test]"` and then `pytest tests/`, and neither step could have succeeded for anyone but the author. The `test` extra held only pytest and httpx, while the suite imports modules that import `networkx` and `openai` when they are loaded, so collection failed in every folder. A second commit found that the mem0 tests checked for the key before the package, so a machine with the key and without the package got 3 failures and 47 errors; the check for the package now comes first. The first commit calls this class of bug "green here, red everywhere". Rejected: UNKNOWN; the commits name no alternative, such as installing every optional package in CI. Evidence: walter-worker commits `f2086ae` and `663d189`; the `integration` marker was registered in `f437a10`.

### ARD-C

The installer called `coworker import-mcp`, a command that never existed, and the error was swallowed. The commit that removed the call also added a test that extracts every `coworker` command from the setup scripts and requires each to be real, with the stated aim that future renames or deletions "can't strand script references". Later commits follow the same pattern and say so: the commit that untracked the `raw/` scratch files adds a guard because "untracking alone would not survive the next `git add -A`". Rejected: fixing the instance only. Evidence: walter-worker commits `d64f86e` and `99c6442`; the headers of the tests in `tests/python/test_repo_hygiene.py` at `aee499f`, each of which names the mistake it comes from.

### ARD-B

The install tests used the developer's real home folder. The commit adds a fixture that runs `setup/install.sh` once into a throwaway home folder with a local stand-in for the skill repository, and rewrites the install tests to use it. The header of `tests/conftest.py` states the rule that followed: "No test may read the developer's real ~/.claude or ~/.coworker." Later commits extend the same idea to single files, for example the project catalog after a test overwrote the real one (walter-worker PR #25). Rejected: UNKNOWN; replacing the home folder for every test is not mentioned in any commit found, and the design records the remaining gap as QUES-G. Evidence: walter-worker commits `c924024` and `67434cf`.

### ARD-A

The first workflow file was added in a commit that also added a license file, the `test` extra, and a contributor guide. It defines three jobs, the Python tests, the wheel check, and shellcheck, with the same triggers as today. The comment on the wheel job gives its reason: building and installing a real wheel guards against the class of bug it calls "works in dev, broken when packaged", such as a missing data file. Rejected: UNKNOWN; the commit names no alternative. The contributor guide was deleted later in commit `788ae8a`. Evidence: walter-worker commit `96b5e46`; `.github/workflows/ci.yml` at that commit.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-A to ARD-H |
