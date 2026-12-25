---
feature: memory-platform
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Decision History, Part 2: November and December 2026

This page is a part of the [memory-platform decision history](memory-platform-decision-history.md), which holds ARD-A to ARD-H. It records the decisions shown by the pull requests merged between commit `634adf1` and commit `aee499f`, and by the two research records of 2026-12-05 in `research/`. Each decision is already in effect in the code. Newest first. Each has an entry in the Evidence Appendix with its reason and the options it rejected; where the evidence names no rejected option, the entry says UNKNOWN.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-S | 2026-12-05 | The notes picked for a feature are saved to a file of their own and given to a session by the SessionStart hook. They are not written into `CLAUDE.local.md`. The file is refreshed when a feature is activated or started and by hand, not on a timer. One file named `off` turns it off. |
| ARD-R | 2026-12-05 | Only notes that state what the user said are picked for a feature, judged by the note's type or its opening words. A note that shares most of its file names, commands and IDs with one already picked counts as a repeat. |
| ARD-Q | 2026-12-05 | Notes for a feature are ranked by search score and cut at a count, with no minimum score. The count is five, each note is cut to 160 characters, and the block says a note can be out of date. |
| ARD-P | 2026-12-05 | Stored notes are attached to a feature and looked up when the feature is activated. A read-only preview is built and shown to the owner before anything is given to sessions, and before any stored label is changed. |
| ARD-O | 2026-12-05 | The SessionStart hook tells a new session how to search earlier notes with `coworker memory search` and a project filter. The hook itself runs no search. |
| ARD-N | 2026-12-05 | Capture skips a lesson when the closest stored lesson has a search score of 0.97 or more, and records the session on the stored lesson. A check that fails stores the lesson. |
| ARD-M | 2026-12-05 | When the model's reply is cut off, capture keeps the lessons that arrived complete. |
| ARD-L | 2026-12-05 | Capture stores each lesson as the extraction wrote it, with mem0's own inference off, and the extraction is given rules for what a lesson is and when it may name the user. |
| ARD-K | 2026-11-25 | A read of the vector store that is not a recall does not count as a use of the lessons it returns. |
| ARD-J | 2026-11-25 | mem0 may use a Qdrant server, selected by the environment variable `COWORKER_QDRANT_URL`. The folder store stays the default. |
| ARD-I | 2026-11-24 | A failed capture writes the reason for the failure at the end of its line in the audit log. |

## Evidence Appendix

### ARD-S

Every writer of `CLAUDE.local.md` reads the whole file, changes it in memory and writes all of it back, with no lock and no temporary file. `coworker feature activate` writes the file and would start the detached refresh at the same moment, so the refresh could overwrite what activation wrote, and a session starting then could load half a file. The adversarial review therefore refuted the first plan and proposed a file with one writer, replaced in one step, delivered through the text the SessionStart hook already returns. The owner saw two previews and agreed to switch it on. Rejected: writing the block into the project's `CLAUDE.local.md`; a daily refresh started from the SessionStart hook, which would finish after the session had already loaded its context; letting an empty search replace a saved file, because a failed search also comes back empty. Evidence: walter-worker PR #55, merged as `36b678b`; `research/2026-12-05-memory-on-feature-advocate.md`, section 4; `research/2026-12-05-memory-on-feature.md`, "Step 3 as built".

### ARD-R

The first preview put facts about single files ahead of the owner's rules and showed one note twice, once in Chinese and once in English. The owner chose to raise the quality and see a second preview before anything was written. Measurement showed that no stored field tells a rule of the owner's from a fact about a file: the attribution field said `user` on 2,392 of 2,622 notes, the provenance field was the same on all, and a note of type `convention` could be a line about which session ran when. What did differ was the opening of the note. Rejected: filtering by a stored field. Evidence: walter-worker PR #54, merged as `ccdaab7`; `research/2026-12-05-memory-on-feature.md`, "Second preview". The limit that the opening is the note's own claim is recorded there too.

### ARD-Q

The review ran the search twice and found the scores of the top 30 hits within a band 0.08 wide, on a scale whose divisor changes with the query, so no fixed threshold separates useful notes from the rest. Ten notes measured 2.5 to 3.2 KB against a `CLAUDE.local.md` of 2.2 KB that is loaded in every session. Rejected: a minimum score; ten notes; sorting by type before the cut, which would keep lessons from ever appearing. Evidence: walter-worker PR #53, merged as `c84f3ab`; `research/2026-12-05-memory-on-feature-advocate.md`, section 3.

### ARD-P

The owner asked on 2026-12-05 whether memory could be searched in the background when a feature is created and the useful information put quietly where a session reads it, and then chose to build it and to see the first result before it was switched on. The proposal's first step was to correct the project labels of stored notes. The review reversed the order: the preview needs no relabel, and the owner's verdict on the preview could change the other steps. It also found the proposed relabel rule wrong as a general rule, because it would have changed about 706 labels, among them 269 from `walter-worker` to `.claude`. Rejected: relabelling first; relabelling every note from its session's folder. Evidence: walter-worker PR #53, merged as `c84f3ab`; `research/2026-12-05-memory-on-feature.md`, "What the owner asked for" and "Outcome"; the advocate report, sections 1 and 5.

### ARD-O

Capture had stored notes after every session since July 2026, and nothing told the next session they exist. The review counted recall calls in 9 of 264 recorded sessions, about 3%. Rejected: pointing the session at `coworker memory query`, which has no project filter and cuts each note to 120 characters; running `coworker memory refresh` at session start, which from another folder replaces the wrong-history rules (QUES-F in the entry design). The research record adds a follow-up: if recall stays near 3% after about 20 new sessions, a pointer is not enough. Evidence: walter-worker PR #50, merged as `6619363`; `docs/features/walter-worker/research/2026-12-05-harness-loop-batch5.md` and its advocate report, in the walter-worker parent feature.

### ARD-N

Storing lessons as written (ARD-L) also removed mem0's merging of similar lessons, so the same lesson could be stored once per session. The number 0.97 was measured on the live store: copies and near-copies scored 0.97 or more, and two different lessons on one topic scored about 0.90. A failed check stores the lesson because, as the code says, storing a duplicate costs less than losing a lesson. Rejected options: UNKNOWN; the pull request names none. Evidence: walter-worker PR #41, merged as `756f1e5`; `src/coworker/memory/capture.py` at `aee499f`.

### ARD-M

The reply is one JSON object with the lessons first. When the model stopped in the middle, the whole object failed to parse, and a comment in the code says about a third of all captures were lost that way. The lessons that arrived complete are still good. Rejected options: UNKNOWN; the pull request names none. The earlier behaviour, failing the whole run, is what this decision replaced. Evidence: walter-worker PR #37, merged as `3ae48d5`.

### ARD-L

mem0's inference ran a second model over each lesson and stored what that model wrote. Because the lesson went in as a user message, the result was phrased as the user's preference: PR #37 counted 2,392 of 2,595 stored lessons attributed to the user. A plain lesson such as "save the page with curl, then grep -n" came back as "User prefers to save pages with curl". Rejected: keeping mem0's inference for captured lessons. Evidence: walter-worker PR #37, merged as `3ae48d5`; `src/coworker/memory/mem0_client.py` at `aee499f`.

### ARD-K

A search adds one to the use count of every lesson it returns and sets its last-used time. The dashboard counted lessons with a search for 1,000 hits, so every page load rewrote 1,000 lessons, took about 16 seconds, and refreshed the last-used time of lessons the curator was about to expire. Two later changes applied the same rule: the duplicate check in capture, and the search that picks notes for a feature, which would otherwise keep its own notes from ever going stale. Rejected: counting or inspecting lessons through a search that counts as a use. Evidence: walter-worker PR #29, merged as `125bc0f` on 2026-11-25; PR #41, merged as `756f1e5`; PR #53, merged as `c84f3ab`.

### ARD-J

Embedded Qdrant locks its folder to one process. The dashboard, the session-end capture, the curator and each memory MCP server open it, so concurrent callers failed, and the callers turned the failure into empty results: the dashboard showed 0 experiences and memories could go unsaved. A Qdrant server accepts many clients at once. Rejected options: UNKNOWN; the pull request names none. Evidence: walter-worker PR #28, merged as `8ddabcf`; `setup/qdrant/README.md` at `aee499f`.

### ARD-I

An audit line for a failed capture said only `error`. The exception went to standard error, which the SessionEnd hook discards, so the failures left no trace of their cause; PR #25 puts the share of failed captures at about 40%. The reason is added at the end of the line so that the fields before it keep their positions. Rejected options: UNKNOWN; the pull request names none. Evidence: walter-worker PR #25, merged as `67434cf`. This answers the logging half of QUES-O in the entry design.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-I to ARD-S from PRs #25, #28, #29, #37, #41, #50, #53, #54 and #55 and the research records of 2026-12-05 |
