---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Memory Platform — Design: the knowledge commands

This is a part of the [memory platform design](memory-platform-design.md). It meets the [PRD part on the knowledge commands](../prd/memory-platform-prd-session-knowledge.md). The clause letters continue from the entry file, which ends at DSGN-J. The behavior was read from the code at `07fe388`, and the points marked "tried" were run on 2026-12-25 with a temporary home folder, a temporary database and a stand-in for the model. The code is `src/ww/analytics/knowledge.py` and `src/ww/analytics/cli_knowledge.py`.

## Design

### DSGN-K — What is called a session summary

This implements PRD-R. Three pieces of work are called a summary of a session:

| | What starts it | What it writes | Specified in |
|---|---|---|---|
| Memory capture | The end of a session | Lessons, skill drafts and graph facts | [DSGN-A](memory-platform-design.md) |
| The outcome summary | The end of a session, or the button on the session's page | The outcome columns of the table `session_summaries` | [analytics-dashboard DSGN-G](../../ui/features/web-dashboard/design/web-dashboard-design-session-page.md) and [DSGN-CY](../../ui/features/web-dashboard/design/web-dashboard-design-live-board.md) |
| The knowledge commands | A person, or an agent that follows the `knowledge` skill | The notes columns of the same table, and the table `knowledge` | This part |

No hook, setup script or service runs a `ww knowledge` command. A session that nobody summarized by hand therefore has an outcome and lessons, but no notes. Where notes exist, the session's page shows them below the outcome, and Data health counts them in a row of their own.

### DSGN-L — `knowledge summarize`

This implements PRD-M and the single-session half of PRD-S. The command takes four steps:

1. It reads the session's row, its messages in order, and its tool calls from the analytics database. An id with no row ends the command with `No session with id '<id>'` and exit status 1. A session without any text or tool call is not sent: the command says that it holds nothing to summarize and exits 1.
2. It builds one prompt (DSGN-O).
3. It asks the model and reads the answer as a JSON object. If the answer is not valid JSON, the text from the first `{` to the last `}` is tried. If that fails too, or if the notes are empty and no card came with them, the step fails.
4. It writes the notes and the cards (DSGN-N), prints `summarized <id> (<n> cards)`, and exits 0.

When no model may be asked, or none answers, the command says so and exits 1. Nothing is written, and the job does not wait in the queue that capture uses. An answer that cannot be read or holds no notes is a failure too: the command says so and exits 1, and the stored notes stay (PRD-AE).

### DSGN-M — `knowledge analyze`

This implements PRD-N and the batch half of PRD-S. `ww knowledge analyze [--since VALUE] [--all]` runs the steps of DSGN-L for each session in a window, oldest first.

| `--since` value | Sessions selected |
|---|---|
| not given, or `yesterday` | Created yesterday, and only then |
| `today` | Created today |
| `N days ago`, `1 day ago` | Created since the start of the day N days back |
| An ISO date such as `2026-07-01` | Created since the start of that day |
| An ISO date with a time, such as `2026-07-01T14:00:00` | Created since that moment |
| `all`, or the flag `--all` without `--since` | Every session |
| Anything else | None: the command names the value and the accepted forms, and exits 1 |

A day is a day of the machine's own clock. The command turns the start of the day into UTC, the form in which the importers store creation times (`utc_iso` in `src/ww/analytics/normalize.py`), and compares the two.

An empty window prints `No sessions found since <value>.` and exits 0. When no model may be asked, the command says so and exits 1 before it starts the batch. Otherwise a session that fails is noted and the batch goes on. At the end the command prints `summarized <done>/<found> sessions (<n> cards)`, and one `skipped <id>: <reason>` line for each failure on the error stream. It exits 1 only when no session was summarized.

A session without any text or tool call is left out, and the command prints how many there were. A session that has notes already is skipped, and the command prints how many there were. `--all` asks for these too: used alone, it takes every session on record, and with `--since`, every session in that window. A row that holds only the outcome summary has no notes.

### DSGN-N — What is stored

This implements PRD-O and PRD-P. Everything goes into the analytics database; the prompt and the model's raw answer are not kept.

**The notes.** The table `session_summaries` has one row per session, which the notes share with the outcome summary. The commands write only their own columns: `context_to_remember`, `efficiency_tip`, `memory_keywords` and `efficiency_score` from the answer, `last_guide_attempt`, which the prompt never asks for, and `generated_at`. A second run replaces these and leaves the outcome as it is. A field that the answer lacks becomes empty text, or 0.0 for the score. A list where text is expected is stored as text, joined by commas, and a score that is not a number is stored as 0.0. Until 2026-12-26 a list made the write fail.

Nine more columns are written by no command: `sop_workflows`, `effective_operations`, `pitfalls_and_fixes`, `wasted_actions`, `bottlenecks`, `think_action_ratio`, `edit_redundancy`, `loop_count` and `user_wait_minutes`. The first five are fields that PRD-O asked for until 2026-12-26. The columns stay, because old rows may hold something in them. `efficiency_score` is a number that the model picks; it has no fixed scale (QUES-T).

**The cards.** Each entry of a list named `cards` in the answer that has a title and a type is a candidate. It belongs to the session that was summarized, whatever session the answer names. The prompt asks for at most three (QUES-G). A candidate is compared only with the stored cards of the same session, in three stages:

1. A key is made from up to twenty different words longer than three characters in the title, summary and type. The key also keeps every word containing a decimal digit, in its original order within the title or summary, even when that word is short or falls outside the twenty-word limit. It removes surrounding punctuation from numeric words, keeps leading signs and decimal digits, and records the following unit for a standalone number or range. Units can be alphabetic, use symbols such as °C and %, or contain a slash as in m/s. The key preserves the case of recognized SI, temperature and data unit symbols in attached and separate forms, including values after a comparison or assignment prefix. This keeps mW and MW distinct while folding ordinary count words such as Backups to lowercase. The exponent marker in a number is case-insensitive. Only stored cards with the same key are looked at further. When the title and summary have no words longer than three characters, the full title, summary and type form the key.
2. The same title makes the candidate a duplicate. For cards of the same type, a different title can match within three single-character edits if the edits affect at most a quarter of the shorter title's character count.
3. Otherwise the model is asked whether the two are the same insight (DSGN-O). "Yes" makes it a duplicate, and any failure counts as "no".

A candidate that is not a duplicate is stored in the table `knowledge`, and one row in the table `knowledge_sessions` links it to its session. The printed number counts only the cards that were stored. A card comes from one session: nothing compares sessions with each other (QUES-U). Cards stored before 2026-12-26 have no link row.

**Who reads it.** `ww status` counts a feature's rows in `session_summaries` and shows the memory keywords of its latest sessions. Since 2026-12-14 that count includes rows that hold only an outcome. It counts cards through `knowledge_sessions`. The dashboard's Memory page counts the notes separately from the outcome summaries. `scripts/bridge_to_obsidian.py` exports both tables.

This clause covers PRD-AA.

### DSGN-O — What is sent to the model

The header, the instruction and the field names are always sent whole. The conversation and the tool calls share the room that is left, and what does not fit is cut from their ends. An answer that is empty or not JSON changes nothing and is reported as a failure (DSGN-L). This clause covers PRD-AE.

This implements PRD-Q. Two kinds of request are sent, both through the model client. The client decides who gets them and takes out known forms of secrets; the [privacy table](memory-platform-design.md#dsgn-h--privacy-and-keys) and [DSGN-J](memory-platform-design.md#dsgn-j--the-model-switch-and-the-redaction) say how.

**The summary request** is one message per session, built in this order:

| Part | Content | Bound |
|---|---|---|
| Header | The project's name, or the working folder when there is none; the feature; the number of messages and of tool calls | none |
| Messages | Each stored message that has text, with its type | 1,500 characters each; together, what the tool calls leave free |
| Tool calls | After all messages: each tool's name, its duration and its arguments. Results are not sent | 400 characters of arguments each; together, half of the room, or what the messages leave free when that is more |
| Task | The instruction to summarize and answer with JSON only, with the four field names, at most three cards, and the language to write in (core-cli DSGN-K, `output.language`) | none |
| Whole prompt | Everything above | 12,000 characters |

The room is what 12,000 characters leave after the header and the task. A part that is cut ends in `…[truncated]`. Known forms of secrets are taken out of each message and each tool call before it is cut ([DSGN-J](memory-platform-design.md#dsgn-j--the-model-switch-and-the-redaction)). Until 2026-12-26 the end of the whole prompt was cut. That is where the task stands, so a session with eight long messages was sent without its instruction (QUES-X).

**The duplicate question** is asked only in stage 3 of DSGN-N. It holds the title, type and summary of up to five stored cards and of the candidate, with no bound on their length.

## Open Questions

The feature has one table of open questions, in the [entry file](memory-platform-design.md#open-questions). QUES-T to QUES-AB there are about the knowledge commands, and so is QUES-G.

## Alternatives Considered

The options that were rejected are in the [decision history](../decision-history/memory-platform-decision-history.md): analysis during a session (ARD-U), and answering a `--since` value that is not understood with yesterday's sessions (ARD-W).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A long session is sent without its instruction, and the notes that come back are of no use | Header and task are always sent whole (DSGN-O) |
| An answer that cannot be read replaces good notes with empty ones | Such an answer writes nothing and is reported as a failure (DSGN-L) |
| A batch resends sessions that already have notes | They are skipped unless `--all` asks for them (DSGN-M) |
| One bad session stops a long batch | Each failure is caught and listed (DSGN-M) |

## Reversibility

Summarizing a session again replaces its notes; the earlier ones are not kept. No command deletes notes or cards. A request that was sent cannot be recalled.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created from the backfilled session-knowledge design (DSGN-A to DSGN-E there), checked against the code at `07fe388`. New since the backfill: the model client asks Claude Haiku, the duplicate question goes through it too, and the row is shared with the outcome summary |
| 0.2 | 2026-12-26 | The clauses name the new requirements PRD-AA |
| 0.3 | 2026-12-26 | DSGN-O: the instruction goes whole, a bad answer changes nothing (PRD-AE) |
| 0.4 | 2026-12-26 | DSGN-L and DSGN-O as built (IMPL-X). The tool calls do not always go whole: in 202 of the 753 sessions in the owner's database that day they alone are longer than the whole prompt may be, so they get at most half of the room when the conversation needs the rest |
| 0.5 | 2026-12-26 | DSGN-M: real times, `yesterday` is that day only, sessions with notes are skipped unless `--all` is given. DSGN-N: cards are linked, and only stored cards are counted (IMPL-Y) |
| 0.6 | 2026-12-26 | DSGN-L, DSGN-M: a session that holds nothing is not sent. DSGN-N: lists are stored as text. DSGN-O: secrets are taken out before the cut |
| 0.6.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.8.0 | 2026-12-27 | The prompt asks for cards (QUES-G) |
| 0.9.0 | 2026-12-27 | DSGN-K: where the notes are shown; DSGN-O: the language of the answer |
| 0.9.1 | 2027-01-02 | DSGN-N distinguishes short cards by their full text when the word key lacks content words and limits fuzzy title matches by title length ([#494](https://github.com/cicidi/walter-worker/issues/494)). |
| 0.9.2 | 2027-01-02 | DSGN-N keeps distinct numeric facts and measurements in the card key. ([#525](https://github.com/cicidi/walter-worker/issues/525)) |
| 0.9.3 | 2027-01-02 | DSGN-N keeps symbolic and slash-separated measurement units in the card key. ([#543](https://github.com/cicidi/walter-worker/issues/543)) |
| 0.9.4 | 2027-01-02 | DSGN-N preserves the case of attached and separate measurement units. ([#551](https://github.com/cicidi/walter-worker/issues/551)) |
