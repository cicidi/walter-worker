---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Lesson Quality in Capture (PRD)

This page is a part of the [memory-platform PRD](memory-platform-prd.md). It adds the requirements PRD-N to PRD-P for what capture stores and what it records when it fails. Capture is the step that turns a finished session's transcript into lessons (PRD-A in the entry PRD). How the code meets these requirements today is in the [lesson-quality design part](../design/memory-platform-design-lesson-quality.md). The requirements were written on 2026-12-12 from behaviour that shipped in walter-worker PRs #25, #37 and #41, and were checked against the code at commit `aee499f`.

## Overview

Three faults were found in what capture stored. A second model rewrote every lesson as a preference of the user: PR #37 counted 2,392 of 2,595 stored lessons attributed to the user. A reply from the model that stopped in the middle lost every lesson of that session. A failed run left a log line that said only "error". The requirements below state what must hold instead.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A stored lesson says what the session found, in the words the extraction wrote | The text in the vector store equals the text the extraction model returned |
| The store does not fill with copies | Capturing the same lesson twice leaves one stored lesson, which records both sessions |
| A cut-off reply does not lose a session | The lessons that arrived complete before the break are stored |
| A failure can be diagnosed | Every failed capture that writes an audit line gives the reason on that line |

## User Stories

As a developer, I want a stored lesson to name me only for what I said, so that the agent does not treat its own earlier choice as my rule.

As a developer, I want a lesson that comes up again to be counted, not stored again, so that searches do not return the same line many times.

As a developer looking into a failed capture, I want the reason in the audit log, so that I do not have to reproduce the failure to learn it.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-N | Capture stores each lesson as the extraction wrote it, with no second rewrite. The extraction is instructed that a lesson must be useful in another session, is a plain statement, names the user only for what the user said in their own words, and that a session without a real task has no lessons. |
| PRD-O | Before storing a lesson, capture checks whether a lesson with the same wording is already stored. If one is, the new lesson is not stored, and the stored lesson records the session that produced it again. A check that fails must not lose the lesson. The check does not count as a use of the stored lesson. |
| PRD-P | When the model's reply is cut off, the lessons that arrived complete are stored and the run is not a failure. When a capture run fails after the transcript was read, its line in the audit log gives the reason. |

## Out of Scope

Applying these rules to `coworker memory train` is not required here; training still differs, which is open question QUES-Q in the [design](../design/memory-platform-design-open-questions.md). Checking that a lesson returned by the model really follows the instructions of PRD-N is not required; the instructions are the whole mechanism. Rewriting the lessons stored before 2026-12-05 is not required.

## Resources Needed

The vector store and the model provider of the entry PRD. Tests are in `tests/python/test_capture.py`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-N, PRD-O and PRD-P, backfilled from PRs #25, #37 and #41 at `aee499f` |
