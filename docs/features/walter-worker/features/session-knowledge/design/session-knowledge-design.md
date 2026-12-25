---
feature: session-knowledge
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Session Knowledge — Design

Requirements are in the [PRD](../prd/session-knowledge-prd.md). Decisions are in the [decision history](../decision-history/session-knowledge-decision-history.md). Behavior below was read from the code and the tests at commit `aee499f`; every file path in this document names a file at that commit. The commands were not run for this document. Where the code does not meet a requirement, the gap is an Open Question, and this document does not pick a side.

This feature details PRD-G of the [memory platform PRD](../../../../memory-platform/prd/memory-platform-prd.md) and follows PRD-G and PRD-H of the [parent walter-worker PRD](../../../prd/walter-worker-prd.md). The memory platform design keeps a one-paragraph statement of these commands in its clause DSGN-G and two rows about them in its privacy table, clause DSGN-H; this design is the detailed statement, and for the knowledge commands it is the authority where the two differ. Terms such as language-model provider, transcript, and SessionEnd hook are in the [parent glossary](../../../design/walter-worker-design.md#glossary); terms used only here are in [Terms](#terms).

## Problem Statement

The analytics database holds every message and tool call of a session, which is too much to read back. The dashboard and `coworker status` need a few lines per session: what to remember, what went well, which topics it touched. Producing those lines needs a language model, and the model runs at an outside provider, so the step that produces them is also the step that sends session content off the machine. The `knowledge` skill told users to run two commands for this months before the commands existed (commit `9ad28ac`).

## Solution

Two commands under `coworker knowledge` read a recorded session from the analytics database, build one bounded prompt from it, send that prompt to the configured provider, and write the reply back into the same database: one summary row per session and, when the reply contains them, knowledge cards. The commands run only when someone runs them. Everything they store stays in the analytics database.

## User Stories

The user stories are in the [PRD](../prd/session-knowledge-prd.md#user-stories).

## Implementation Decisions

Analysis runs after the fact and on request, never during a session (ARD-A). The prompt carries the session's own text and is bounded in two ways, per message and in total, so that a long session cannot build a request the provider rejects (ARD-C). The provider order, DeepSeek first and Gemini as the fallback, is the memory platform's decision ARD-B and is not decided again here. A reply that is not valid JSON does not stop a batch: the session still gets a row (ARD-C); what that does to an earlier summary is QUES-D.

## Design

### DSGN-A — Two things are called a session summary

walter-worker uses the words "session summary" for two different pieces of work. This clause separates them, because the commits that speak of "the summary" do not touch this feature.

| | The summary at session end | The summary of this feature |
|---|---|---|
| What runs | `coworker memory capture`, then `coworker memory close` | `coworker knowledge summarize` or `coworker knowledge analyze` |
| What starts it | Claude Code's SessionEnd hook, once per session (walter-worker PR #22, commit `a91ebbd`); for OpenCode, the plugin when OpenCode quits (commit `6afaf5b`) | A person, or an agent following the `knowledge` skill |
| What it reads | The session's transcript file | The session's rows in the analytics database |
| What it writes | Lessons in the vector store, proposed skills, facts for the knowledge graph | One row in the table `session_summaries`, and rows in the table `knowledge` |
| Specified in | The [memory platform design](../../../../memory-platform/design/memory-platform-design.md), clause DSGN-A | This design |

The hook `src/coworker/analytics/hooks/on-session-end.sh` runs only the two memory commands. No hook, no installer step, and no scheduled job in the repository runs a `coworker knowledge` command: a search of `src/`, `setup/`, and `.opencode/` at `aee499f` finds the commands only in the module that defines them, and the only shipped text that tells anyone to run them is the `knowledge` skill. So the table `session_summaries` is filled only when someone runs these commands, and a session that ends normally has memory lessons but no summary row. Because nothing runs them inside a session, their failure cannot block one. This implements PRD-F.

### DSGN-B — `knowledge summarize`

`coworker knowledge summarize SESSION_ID` takes one session id (`src/coworker/analytics/cli_knowledge.py`). It works in four steps.

1. It reads the session's row from the table `sessions`, all its rows from `messages` in sequence order, and all its rows from `tool_calls`. An id with no row in `sessions` ends the command here with the message `No session with id '<id>'` and exit status 1; nothing has been sent.
2. It builds one prompt from those rows (DSGN-E).
3. It sends the prompt to the provider and reads the reply as a JSON object. If the reply is not valid JSON, it looks for the text between the first `{` and the last `}` and tries that. If nothing parses, or the result is not an object, the reply counts as an empty object.
4. It writes the summary row and any knowledge cards (DSGN-D), then prints `summarized <id> (<n> cards)` and exits 0.

When no provider key is set, the command prints `No LLM provider configured. Set DEEPSEEK_API_KEY or GEMINI_API_KEY in the environment.` and exits 1 without sending anything. When every configured provider fails, it prints the last provider error and exits 1; nothing is written. Any other error is printed after the session id, with exit status 1. Because step 3 turns an unusable reply into an empty object, such a reply is not an error: the command still writes a row and reports success (QUES-D). This implements PRD-A and the single-session half of PRD-G.

### DSGN-C — `knowledge analyze`

`coworker knowledge analyze [--since VALUE] [--all]` summarizes every session in a window, in order of creation time, with the four steps of DSGN-B for each.

| `--since` value | Sessions selected |
|---|---|
| not given, or `yesterday` | Created on or after yesterday's date, so the window includes today |
| `today` | Created on or after today's date |
| `N days ago`, with a whole number N | Created on or after the date N days back |
| An ISO date such as `2026-07-01`, or a date with a time | Created on or after that date; a time of day is ignored |
| `all`, or the flag `--all` | Every session; `--all` wins when both are given |
| Anything else | None: the command prints `Unrecognised --since value` with the value and the accepted forms, and exits 1 without sending anything |

The lower bound is a calendar date taken from the machine's local clock and compared as text with each session's stored creation time (`src/coworker/analytics/knowledge.py`, lines 256 to 303 at `aee499f`). Session times are stored in UTC by the importers (`src/coworker/analytics/normalize.py`), so a session can fall on the other side of the bound than the user expects. By inference from the code, in a time zone ahead of UTC a session from the first hours of the local day is stored with the previous day's date and is missed by `--since today` (QUES-F).

When the window holds no session, the command prints `No sessions found since <value>.` and exits 0. Otherwise it summarizes each session. A session that raises an error, or whose id has disappeared, is recorded as skipped and the batch goes on. At the end the command prints `summarized <done>/<found> sessions (<n> cards)` and one `skipped <id>: <reason>` line per skipped session on the error stream. It exits 0 when at least one session was summarized and 1, with `No session could be summarised.`, when none was. With no provider key set, every session is skipped for that reason and the exit status is 1.

The command does not look at whether a session already has a summary. Every run sends every session in the window again and replaces its row (QUES-G). This implements PRD-B and the batch half of PRD-G.

### DSGN-D — What is stored, and where

Everything these commands store goes into the analytics database: the file named by the environment variable `COWORKER_ANALYTICS_DB` when it is set, and `~/.coworker/analytics/analytics.db` otherwise. They write no other file, nothing in the vector store, and nothing in the knowledge graph. The prompt and the provider's raw reply are not stored anywhere. The database and its other tables belong to the [analytics listener design](../../analytics-listener/design/analytics-listener-design.md).

**The summary row.** The table `session_summaries` has one row per session id. The commands write the row with a statement that replaces the whole row, so a second run for the same session leaves one row with the new values (`knowledge.py`, lines 201 to 219).

| Column | Value written |
|---|---|
| `session_id` | The session's id |
| `context_to_remember` | The reply's field of that name, or empty text |
| `efficiency_tip` | The reply's field of that name, or empty text |
| `memory_keywords` | The reply's field of that name, or empty text |
| `efficiency_score` | The reply's field of that name, or 0.0 |
| `last_guide_attempt` | The reply's field of that name; the prompt never asks for it, so in practice empty text |
| `generated_at` | The local time of the write, without a time zone |

The table has nine more columns: `sop_workflows`, `effective_operations`, `pitfalls_and_fixes`, `wasted_actions`, `bottlenecks`, `think_action_ratio`, `edit_redundancy`, `loop_count`, and `user_wait_minutes`. These commands never write them, and because the row is replaced whole, they are empty after every run. The first five are fields PRD-C requires, so PRD-C is met for three of its eight fields only (QUES-A). The values are stored as the model returned them, with no check of type or range; the prompt shows `efficiency_score` only as `0.0`, with no scale.

**Knowledge cards.** When the reply has a list named `cards`, each entry that is an object with a non-empty `title` and `type` becomes a candidate. A candidate without a session or a project gets the session's id and project. Each candidate is inserted into the table `knowledge` with its title, type, session id, project, summary, the lists `skills` and `evidence` written as JSON text, and the local time.

A candidate is skipped as a duplicate only against cards already stored for the same session, in three stages (`knowledge.py`, lines 78 to 101):

1. A key is computed from up to twenty of the distinct words longer than three letters in the title, summary, and type. Only stored cards with the same key go on to the next stages.
2. A stored card with the same title, or with the same type and a title at most three single-character edits away, makes the candidate a duplicate.
3. Otherwise the provider is asked whether the two are the same insight (DSGN-E); a "yes" makes it a duplicate, and any failure counts as "no".

The number the commands print as `cards` is the number of candidates, including those skipped as duplicates (QUES-J).

Two requirements are not met here. The prompt never asks the model for cards, so cards appear only when a model adds them unasked; the memory platform design tracks that as its QUES-G. Nothing compares sessions with each other, so the rule in PRD-D that a card stands for a pattern seen in two or more sessions is not implemented (QUES-B). The table `knowledge_sessions`, which is meant to link a card to the sessions it came from, is never written by any code in the repository; `coworker status` and the dashboard count cards through that table and therefore count none of the cards these commands store (QUES-C). These rules implement PRD-C and PRD-D except for QUES-A, QUES-B, and QUES-C.

### DSGN-E — What leaves the machine

The commands send two kinds of request. Nothing else is sent: no telemetry, no session id, and no tool results.

**The summary request.** One request per session summarized, holding a single user message: the prompt. The prompt is built in this order (`knowledge.py`, lines 159 to 198).

| Part | Content | Bound |
|---|---|---|
| Header | The session's project name, or its working folder path when the project is empty; its feature name; the number of messages; the number of tool calls | — |
| Transcript, messages | Each stored message with non-empty text, as its type and its text, in sequence order. The text is whatever the analytics listener stored: the user's prompts and the assistant's replies | 1,500 characters per message |
| Transcript, tool calls | After all messages, each stored tool call as the tool's name, its duration when known, and its stored arguments | 400 characters of arguments per call |
| Task | The instruction to summarize the session and reply with JSON only, with the four field names `context_to_remember`, `efficiency_tip`, `memory_keywords`, and `efficiency_score` | — |
| Whole prompt | Everything above | 12,000 characters |

The total bound is applied by cutting the end of the finished prompt and appending the marker `…[truncated]`. The task instruction is the last part, so when the header and transcript together reach 12,000 characters, the instruction and some or all of the tool calls are cut off, and the provider receives a transcript with no question. Eight messages of 1,500 characters are enough for that (QUES-E; read from the code, not reproduced). Tool arguments can contain shell commands, file paths, and text an agent wrote into a file, so a secret typed in a prompt or passed to a tool can be in the request.

The request goes through walter-worker's shared language-model client (`src/coworker/memory/llm.py`), with temperature 0.3, at most 1,000 reply tokens, and a JSON reply requested.

| Order | Used when | Endpoint | Model |
|---|---|---|---|
| 1 | `DEEPSEEK_API_KEY` is set | `https://api.deepseek.com` | `deepseek-v4-flash`, or the first name in the environment variable `COWORKER_LLM_MODELS` when it is set |
| 2 | `GEMINI_API_KEY` is set, and provider 1 is not configured or has failed | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-flash-latest` |

When the first provider fails and the second is configured, the same prompt is sent to both. The client's retries and time limits are stated in the memory platform design, clause DSGN-A. Keys are read from the process environment only; the installer's closing message tells users to put them in `~/.coworker/.env`, which no code reads, and the memory platform design tracks that as its QUES-D.

**The duplicate question.** Sent only in stage 3 of the duplicate check in DSGN-D, so only when a candidate card shares its key with a stored card of the same session and neither title rule decided. It holds the title, type, and summary of up to five stored cards and of the candidate, with the question whether they are the same insight, answered YES or NO. It goes to `https://api.deepseek.com/v1` with the model `deepseek-chat` and at most 10 reply tokens, and only when `DEEPSEEK_API_KEY` is set. It does not use the shared client, so it has no Gemini fallback and ignores `COWORKER_LLM_MODELS` (QUES-H).

With neither key set, no request of either kind is sent. An unknown session id and an unrecognized `--since` value end the command before any request. This implements PRD-E.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| Whether session text may be sent to an outside provider at all, and to which | 人决定 | memory-platform QUES-D; the current behavior is DSGN-E |
| Which summary fields the commands must fill | 人决定 | QUES-A |
| Whether cards need cross-session detection | 人决定 | QUES-B |
| Whether an ended session should get a summary row automatically | 人决定 | UNKNOWN; DSGN-A states that nothing does it today, and no decision on it was found |
| Whether the provider still serves the model name `deepseek-chat` | AI 查 | UNKNOWN; not checked, because the commands were not run (QUES-H) |
| Whether stored session times are always UTC | AI 查 | `src/coworker/analytics/normalize.py` at `aee499f` for the importers; older rows are UNKNOWN (QUES-F) |

## Testing Decisions

The reading, prompt-building, storing, and duplicate rules are tested directly against an in-memory database with the language model replaced by a stand-in, so no test sends a request. The two commands are tested at the command level with the summarizing step replaced. No test builds a prompt long enough to lose its instruction, and no test checks which columns a second run leaves empty. The cases are in the [test plan](../test-plan/session-knowledge-test-plan.md).

## Out of Scope

Recording sessions, the dashboard's pages, `coworker status`, memory capture, and the language-model client's retry rules are specified in the features the [PRD](../prd/session-knowledge-prd.md#out-of-scope) names. Exporting summaries to an Obsidian vault is done by `scripts/bridge_to_obsidian.py`, which the [dev-tooling design](../../dev-tooling/design/dev-tooling-design.md) describes in its clause DSGN-F.

## Further Notes

Three readers use what this feature stores. `coworker status` counts a feature's summary rows and shows the `memory_keywords` of its ten most recent sessions as recent topics ([core CLI design](../../core-cli/design/core-cli-design.md), clause DSGN-D). The dashboard shows a session's summary, averages `efficiency_score`, and groups sessions by `bottlenecks` ([analytics dashboard design](../../analytics-dashboard/design/analytics-dashboard-design.md)); since `bottlenecks` is never written, that grouping is empty for real data. `scripts/seed_dashboard.py` writes invented rows into both tables, including the nine columns these commands leave empty.

The `knowledge` skill's text and the commands disagree in several places; they are collected in QUES-I. The shared client's header still names a Claude Haiku fallback that does not exist, as the memory platform design notes.

## Alternatives Considered

Summarizing during the session was rejected when the feature was planned: the 2026-06-11 product document lists real-time analysis as a non-goal (ARD-A). Sending only the message and tool-call counts was the first implementation and was replaced, because the model was asked to summarize a session it had not been shown (ARD-C). Answering an unrecognized `--since` value with yesterday's sessions was the earlier behavior and was replaced by an error (ARD-C). Failing a batch on a reply that is not JSON was rejected in the same commit. For deduplicating cards, an exact-match rule alone is what the three-stage check replaced; the commit names no other option (ARD-B).

## Drawbacks

Every summary costs one provider request and sends up to 12,000 characters of a session off the machine. The summary has four fields where the table, the dashboard, and the skill expect more. Summaries exist only for sessions someone chose to summarize. The stored values are whatever the model returned.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A secret in a prompt or a tool argument reaches the provider | Not mitigated; the content and the bounds are documented in DSGN-E |
| A long session is sent without its instruction and stores an empty summary | Not mitigated (QUES-E, QUES-D) |
| An unusable reply replaces a good summary with empty fields | Not mitigated; the command reports success (QUES-D) |
| A batch re-sends sessions that were already summarized | Not mitigated; the user controls it only through the window (QUES-G) |
| One bad session stops a month-long batch | Each session's error is caught and listed; the batch continues (DSGN-C) |
| The commands run without a key and look as if they found nothing | They exit 1 and name the missing keys (DSGN-B) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | The commands ask for and store four fields, while PRD-C, the `knowledge` skill, and the table expect nine text fields and four measurements; five required fields are never written, and `efficiency_score` has no stated scale. Extend the prompt, or reduce the skill and the table to what is written? | Found in `knowledge.py` at `aee499f`. The dashboard's bottleneck grouping reads a column that is always empty. | cicidi | no |
| QUES-B | The `knowledge` skill and PRD-D say a card is produced only for a pattern seen in two or more sessions. No code compares sessions, and the prompt never asks for cards. Build the cross-session step, or change the promise? | The missing request for cards is memory-platform QUES-G. The missing comparison was found at `aee499f`. | cicidi | no |
| QUES-C | Nothing writes the table `knowledge_sessions`, so `coworker status` and the dashboard count no cards for a feature or a session. Write a link row when a card is stored? | A comment in `src/coworker/analytics/db.py` at `aee499f` says the table is populated outside this codebase; no such writer was found. | cicidi | no |
| QUES-D | A reply that is empty or not JSON still writes a row of empty fields, replaces an earlier good summary, and is reported as success. A value that is a list or an object is not checked before the write. Keep the old row and report the failure? | Read from `knowledge.py` at `aee499f`. Writing a row on a non-JSON reply was chosen in commit `9ad28ac` so that a batch goes on; replacing a good row is a side effect that commit does not mention. Not reproduced. | cicidi | no |
| QUES-E | The 12,000-character bound cuts the end of the prompt, where the instruction and the tool calls are. A session with about eight long messages is sent without its instruction. Reserve room for the instruction and cut the transcript instead? | Read from `knowledge.py`, lines 193 to 198, at `aee499f`; not reproduced, and what the provider replies is UNKNOWN. The only test of the bound checks the length. With QUES-D, the likely result is an empty summary reported as success. | cicidi | yes |
| QUES-F | The `--since` bound is a local calendar date compared as text with stored times, which the importers write in UTC, and `yesterday` also selects today's sessions. Compare real times, and decide what "yesterday" means? | Read from `knowledge.py` and `normalize.py` at `aee499f`. | cicidi | no |
| QUES-G | `analyze` re-sends and replaces every session in the window, including ones already summarized. Skip those unless a flag asks for them? | Found at `aee499f`. The `knowledge` skill's other branch speaks of "sessions not yet summarized"; this branch does not. | cicidi | no |
| QUES-H | The duplicate question goes straight to DeepSeek with the fixed model name `deepseek-chat`, outside the shared client, so it has no fallback and ignores the model override. Route it through the shared client? | Found at `aee499f`. Whether that model name is still served is UNKNOWN. A failure counts as "not a duplicate". | cicidi | no |
| QUES-I | `skills/knowledge/SKILL.md` describes a branch that writes Obsidian cards with a local Ollama model and forbids remote APIs, a table named `message`, a skill `/bug heal`, and nine summary fields. No code implements the Ollama branch, the table is `messages`, and that skill is not in this repository. Rewrite the skill to match the commands? | Found by comparing the skill with the code at `aee499f`. Only the commands in the skill's code blocks are checked by a test. | cicidi | no |
| QUES-J | The printed card count includes candidates that were skipped as duplicates. Count only stored cards? | Read from `knowledge.py` at `aee499f`. | cicidi | no |
| QUES-K | Both commands import the `openai` package before any error handling, and a base install does not include it. Without it they end with a Python traceback. Print a one-line hint to install the `memory` extra? | Read from `cli_knowledge.py`, `llm.py`, and `pyproject.toml` at `aee499f`; not reproduced. | cicidi | no |

## Reversibility

A summary row is replaced by summarizing the session again, at the cost of one more request; the earlier values are not kept. No command deletes a summary row or a knowledge card. Both can be removed with SQL against the analytics database, and the whole database can be restored only from a copy the user made, because these commands take no backup. A request that has been sent cannot be recalled.

## Terms

| Term | Meaning |
|---|---|
| Analytics database | The local SQLite file that holds recorded sessions, by default `~/.coworker/analytics/analytics.db` |
| Session summary (this feature) | The row in the table `session_summaries` that `coworker knowledge` writes for one session |
| Session summary (session end) | Memory capture and close, run by the SessionEnd hook; specified in the memory platform design |
| Knowledge card | A row in the table `knowledge`: a short titled note with a type such as trap or decision |
| Prompt | The single text sent to the provider for one session |
| Window | The set of sessions `knowledge analyze` selects with `--since` or `--all` |
| Candidate | A card in the model's reply that has a title and a type, before the duplicate check |
| Shared client | walter-worker's language-model client in `src/coworker/memory/llm.py`, which tries DeepSeek and then Gemini |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`; gaps recorded as QUES-A to QUES-K (ARD-D) |
