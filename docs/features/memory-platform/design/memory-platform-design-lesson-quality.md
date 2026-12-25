---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Lesson Quality in Capture (Design)

This page is a part of the [memory-platform design](memory-platform-design.md). It specifies what changed in capture after that design was written: lessons are stored as written (DSGN-M), a lesson that is already stored is skipped (DSGN-N), and a reply that was cut off or a run that failed leaves a usable record (DSGN-O). Requirements are in the [lesson-quality PRD part](../prd/memory-platform-prd-lesson-quality.md). Decisions are ARD-I and ARD-L to ARD-N in the [December 2026 decision history](../decision-history/memory-platform-decision-history-02-2026-12.md). Open questions QUES-Q onward are in the [open questions part](memory-platform-design-open-questions.md).

Capture is the step that runs once after a session ends and asks a language model for lessons, candidate skills and graph facts (entry design, DSGN-A). Everything below was read from `src/coworker/memory/capture.py`, `mem0_client.py` and `audit.py` at commit `aee499f`. The changes came in walter-worker PR #25 (`67434cf`), PR #37 (`3ae48d5`) and PR #41 (`756f1e5`).

## DSGN-M — Lessons are stored as the extraction wrote them

**Before.** Capture handed each lesson to mem0 with mem0's own inference on. mem0 then ran a second model call over the lesson and stored what that model wrote. The lesson went in as a user message, so the result was phrased as something the user said. PR #37 reports that 2,392 of 2,595 stored lessons were attributed to the user this way.

**Now.** Capture stores each lesson with mem0's inference off. The text in the vector store is the text the extraction model returned, unchanged. In the installed mem0 2.0.14 this path computes the embedding on the machine and makes no model call (`mem0/memory/main.py`, the `infer=False` branch). Other mem0 versions are UNKNOWN, because `pyproject.toml` allows any `mem0ai>=0.1`.

**Lesson rules.** The request to the extraction model carries four rules for every lesson:

| Rule | Text of the rule, in short |
|---|---|
| Useful later | A lesson must still be useful in a different session. One-off facts are left out: counts, dates, branch names, test totals, what this session happened to do. |
| Plain statement | A lesson is written as a plain statement of the rule or the fact. |
| Naming the user | A lesson says the user requires, prefers or decided something only when the user said so in their own words in the transcript. What the assistant chose is described as an approach that worked, without naming the user. |
| No task, no lessons | A session with no real task, such as only startup messages, a greeting or a model check, returns an empty list. |

The rules are instructions to a language model. Nothing in the code checks that a returned lesson follows them. The third rule is what the feature-notes filter relies on (DSGN-J in the [feature-notes part](memory-platform-design-feature-notes.md)).

**Stored fields.** Each lesson is stored with its type, the project label, a topic, a problem, the session it came from, state `active`, a use count of 0 and the time stored. These fields are unchanged from before PR #37.

This clause implements PRD-N. It applies to capture. `coworker memory train` still stores lessons through mem0's inference (QUES-Q).

## DSGN-N — A lesson that is already stored is skipped

Turning mem0's inference off also removed mem0's merging of similar lessons. Capture therefore checks each lesson itself before storing it.

**The check.** Capture searches the vector store for the one stored lesson closest to the new lesson's text. The search does not count as a use (DSGN-S in the [data-flows part](memory-platform-design-data-flows.md)). When the search score of that lesson is 0.97 or more, the new lesson counts as already stored and is not stored again. The code comment gives the basis for the number: on the live store, copies and near-copies scored 0.97 or more, and two different lessons on one topic scored about 0.90 (`capture.py:405-408` at `aee499f`).

**The record on the stored lesson.** When a lesson is skipped, the stored lesson gets the session's id added to its `seen_sessions` list, unless that session is already in the list or is the session the lesson first came from. So the store shows how often a lesson came back.

**Failure.** When the search fails or returns nothing, the lesson is stored. The code states the reason: storing a duplicate costs less than losing a lesson.

**Scope of the search.** The search is not limited to the session's project or to active lessons. Inference from the code, not covered by a test: a lesson already stored under another project, or one that is stale or archived, also makes capture skip the new copy (QUES-R).

**Effect on the audit line.** The `lessons=` number in a successful audit line counts the lessons stored, so a skipped lesson is not counted.

This clause implements PRD-O.

## DSGN-O — Cut-off replies and failed runs

**A reply that was cut off.** The extraction model answers with one JSON object that lists the lessons first, then the candidate skills and the graph facts. When the model stops in the middle, the object cannot be parsed. Capture then reads the lessons one by one up to the break and keeps every lesson that arrived complete. A comment in the code says about a third of all captures were lost to this before PR #37 (`capture.py:438-441` at `aee499f`).

| Reply | Result |
|---|---|
| A complete JSON object | Lessons, candidate skills and graph facts are all used |
| Cut off after at least one complete lesson | The complete lessons are stored. Candidate skills and graph facts are dropped for this session. The audit line says `ok`. Capture exits 0. |
| Cut off before the first complete lesson, or not JSON at all | An error, as before: an audit line marked `error`, exit status 1 |

A warning that the reply was cut off goes to standard error, which the detached run discards. Nothing else records that the candidate skills and graph facts of that session were lost (QUES-S).

**The reason for a failure.** A failed run writes one line to `~/.coworker/memory/audit.log`. Since PR #25 that line ends with the reason. The line keeps its earlier fields in their earlier positions and adds `reason="<exception type>: <message>"` at the end, quoted as a JSON string and cut to 500 characters:

```text
2026-12-05T10:00:00Z sync stop <session id> tool=session-end lessons=0 ms=<milliseconds> error reason="RuntimeError: provider said 429"
```

Before PR #25 the line said only `error`, and the exception text went to standard error, which the SessionEnd hook discards. This answers the logging half of QUES-O in the entry design. A transcript that cannot be read still writes no audit line at all, as the entry design states.

This clause implements PRD-P.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-M, DSGN-N and DSGN-O for PRs #25, #37 and #41 |
