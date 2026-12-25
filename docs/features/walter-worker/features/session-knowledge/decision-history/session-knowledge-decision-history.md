---
feature: session-knowledge
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Session Knowledge — Decision History

Decisions about the `coworker knowledge` commands. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected. Only decisions that are in effect at commit `aee499f` are listed, and each names the commit that shows it. Where a commit names no rejected option, the entry says UNKNOWN.

Which provider is called first, and that Gemini is the fallback, is decided in the [memory platform decision history](../../../../memory-platform/decision-history/memory-platform-decision-history.md), entry ARD-B there. Running memory capture at the end of a session is entry ARD-H there. Neither is repeated here.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-D | 2026-12-12 | This sub-feature is written from the code at `aee499f` as the detailed specification under the memory platform's requirement PRD-G. The memory platform keeps its short statement, and gaps are recorded as Open Questions. |
| ARD-C | 2026-09-25 | Session summarizing is reachable as two commands, `coworker knowledge summarize` and `coworker knowledge analyze`. The prompt carries the session's transcript, bounded per message and in total. An unrecognized `--since` value is an error. A reply that is not JSON does not stop a batch. |
| ARD-B | 2026-07-08 | A knowledge card is checked against the cards already stored for its session in three stages: a word-based key, then title similarity, then a question to DeepSeek. |
| ARD-A | 2026-06-12 | Session analysis runs after the session, on request, over the analytics database, and stores its results in that database. It does not run while a session is in progress. |

## Evidence Appendix

### ARD-D

The backfill of 2026-12-12 found that these commands had one requirement and one paragraph of design in the memory platform, while the task asked for an exact statement of what is stored and what leaves the machine. The parent decision ARD-B says a backfill states what the code does today and records each gap as an Open Question. The detailed statement is placed under walter-worker because the commands are part of the `coworker` command-line tool and read the analytics database. Rejected: adding the detail to the memory platform design, which a backfill writer may not edit beyond a link. Whether the memory platform's clause DSGN-G should now be reduced to a link is left to the owner. Evidence: the backfill task brief of 2026-12-12 (session note); the [parent decision history](../../../decision-history/walter-worker-decision-history.md), entry ARD-B; `docs/features/memory-platform/design/memory-platform-design.md` at `aee499f`.

### ARD-C

The `knowledge` skill documented both commands while the command-line tool had no `knowledge` group, so every user who followed the skill got "No such command". The module behind them existed and was tested, and nothing called it. Wiring it up showed three defects, which the same commit fixed. The prompt was a line of counts and no session text, so the model was asked to summarize a session it had not been shown. A card with no title or no type raised an error that abandoned the rest of a batch. `--since` accepted any text and used yesterday's date for all of it, so the documented `--since 2026-07-01` quietly returned one day. The commit also makes a reply that is not JSON stop aborting a batch: "the session still gets its summary row". Rejected: leaving the skill as the only caller, and answering an unrecognized `--since` with yesterday's sessions. The commit message also states that both error paths exit non-zero. Evidence: walter-worker commit `9ad28ac`; the bound of 12,000 characters and its end-of-prompt cut are in `src/coworker/analytics/knowledge.py` at `aee499f`, and the design records the effect of that cut as QUES-E.

### ARD-B

The commit adds the three stages: a key computed from the card's main words, an exact or near match of titles, and a question to DeepSeek whether two cards are "the SAME insight". Its message gives one reason, "preventing duplicate knowledge entries per session". Rejected: UNKNOWN; the commit names no alternative. The direct call to DeepSeek with the model name `deepseek-chat`, outside the shared client, dates from this commit; the design records it as QUES-H. Evidence: walter-worker commit `8cf4204`.

### ARD-A

The first commit of the feature adds a `knowledge` skill and a module that reads sessions from the analytics database and writes a summary table. The product document dated the day before lists among its non-goals "No real-time analysis — runs offline, not during active sessions". Rejected: analysis during the session, as that non-goal states. The same document planned to run the analysis through a headless OpenCode instance. That plan is not what the code does at `aee499f`, where the commands call a provider through the shared client; when and why that changed is UNKNOWN. Evidence: walter-worker commit `5aa3871`; `docs/features/walter-worker/prd/2026-06-11-knowledge-skill-prd.md` at `aee499f`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-A to ARD-D |
