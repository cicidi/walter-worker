---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Feature Notes and Session Start (Test Plan)

This page is a part of the [memory-platform test plan](memory-platform-test-plan.md). Each case names the requirement from the [feature-notes PRD part](../prd/memory-platform-prd-feature-notes.md) it covers and the test that implements it at commit `aee499f`. The Python tests replace the vector store with a stand-in and point the home folder at a temporary folder, so they need no key and touch no real store. The hook tests are bats tests: shell tests that run the real SessionStart hook script against a temporary home folder. The tests were read, not run, when this page was written.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-K | PRD-K | Without `--write` nothing is saved; with it the block is saved; an empty search does not wipe a saved file; the off switch saves nothing and searches nothing; an unknown feature is an error. The file is written in one step with no temporary file left, a name that is not a plain file name is refused, and the background refresh is detached, logged, started with a command line that ignores the folder it starts in, and is not an error when it cannot start. Activating or starting a feature asks for the refresh, and activating a feature that does not exist does not. | `tests/python/test_inject.py` `TestFeatureNotesCommand` (five tests) and `TestNotesFile` (six tests); `tests/python/test_cli.py` `TestFeatureActivate` `test_feature_activate`, `test_feature_activate_missing`; `tests/python/test_feature_worktree.py` `test_feature_start_activates_in_the_worktree` |
| TST-L | PRD-L | The search text joins the feature's fields and skips empty ones. Only the feature's projects are searched, and the search does not count as a use. The best scores across projects are taken up to the limit. A note that mostly repeats one already picked is skipped, and a note stored in two languages is picked once. Only what the user said counts as a rule, a preference always counts, and lower-ranked notes fill the limit. The block is marked, cut short, says notes can be outdated, and says so when nothing matches. | `tests/python/test_inject.py` `TestNotesForAFeature` (ten tests) |
| TST-M | PRD-M | The hook says how to search when notes were captured and says nothing on a machine that never captured any. It gives the notes of the session's feature, five at most, and puts them last. It says nothing when the file is absent, holds no note line, or belongs to another feature. A file named `off` turns the notes off. A feature name that is not a plain file name reads no file. | `tests/hooks/on-session-start.bats`: "says how to search earlier sessions when notes were captured", "does not mention the notes on a machine that never captured any", "gives the session the notes picked for its feature, five at most", "the picked notes come last, so a failing harness check is not glued onto a note", "says nothing about picked notes when the file is absent, empty of notes, or for another feature", "a file named off turns the picked notes off", "a feature name that is not a plain file name reads no notes file" |

The shared test setup replaces the background refresh with a stub in every test that does not ask for the real one (`tests/python/conftest.py`), so no test starts a search against the developer's own store. Not covered today: a refresh without `DEEPSEEK_API_KEY` (QUES-AC), a feature whose project labels match no note (QUES-V), a search that fails for one project of several, and the clause of PRD-M that the hook does not slow a session's start. The open questions are in the [design](../design/memory-platform-design-open-questions.md).

## Test Execution Order

Run `tests/python/test_inject.py` first, then the two feature tests in `test_cli.py` and `test_feature_worktree.py`, then `tests/hooks/on-session-start.bats`. The order does not matter for correctness; each test is independent.

## Expected Pass Threshold

Every test named in a case must pass; the threshold is 100%. None of them is gated on a key, so a skipped test here means the run is incomplete.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-K | TST-K |
| PRD-L | TST-L |
| PRD-M | TST-M |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-K, TST-L and TST-M, mapped to the tests at `aee499f` |
