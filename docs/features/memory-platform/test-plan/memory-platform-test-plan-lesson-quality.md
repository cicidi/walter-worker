---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Lesson Quality in Capture (Test Plan)

This page is a part of the [memory-platform test plan](memory-platform-test-plan.md). Each case names the requirement from the [lesson-quality PRD part](../prd/memory-platform-prd-lesson-quality.md) it covers and the test that implements it at commit `aee499f`. Every test named here replaces the language model and the vector store with stand-ins, so it makes no outside call and needs no key. The tests were read, not run, when this page was written.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-N | PRD-N | Session-end lessons are stored with mem0's inference off, the client passes that setting through, and both extraction requests carry the lesson rules | `tests/python/test_capture.py` `TestLessonsAreStoredAsWritten`: `test_session_end_lessons_skip_mem0_inference`, `test_the_client_passes_infer_false_through`, `test_the_prompts_carry_the_lesson_rules` |
| TST-O | PRD-O | A stored copy is not stored again, the check does not count as a use, a different lesson on the same topic is stored, the same session is recorded once, and a failing search still stores the lesson | `tests/python/test_capture.py` `TestDuplicateCheck`: `test_a_stored_copy_is_not_stored_again`, `test_the_check_does_not_count_as_a_use`, `test_a_different_lesson_on_the_same_topic_is_stored`, `test_the_same_session_is_recorded_once`, `test_a_failing_search_still_stores_the_lesson`, `test_search_skips_use_tracking_when_asked` |
| TST-P | PRD-P | Complete lessons before a break are stored; a reply with no complete lesson, and a reply that is not JSON, are still errors; the exception text of a failed run reaches the audit log | `tests/python/test_capture.py` `TestACutOffReplyKeepsItsCompleteLessons`: `test_complete_lessons_before_the_break_are_stored`, `test_a_reply_with_no_complete_lesson_is_still_an_error`, `test_a_reply_that_is_not_json_is_still_an_error`; `TestSessionEndErrorIsAudited`: `test_exception_text_reaches_the_audit_log` |

Not covered today: whether a lesson returned by a real model follows the lesson rules, which no mocked test can show. Also not covered: a duplicate found under another project or in a stale or archived state (QUES-R), the candidate skills and graph facts that a cut-off reply drops (QUES-S), and lessons stored by `memory train` (QUES-Q). The open questions are in the [design](../design/memory-platform-design-open-questions.md).

## Test Execution Order

Run the four classes of `tests/python/test_capture.py` named above in any order, after the vector-store tests of the entry test plan. Each test is independent.

## Expected Pass Threshold

Every test named in a case must pass; the threshold is 100%. None of them is gated on a key.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-N | TST-N |
| PRD-O | TST-O |
| PRD-P | TST-P |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-N, TST-O and TST-P, mapped to the tests at `aee499f` |
