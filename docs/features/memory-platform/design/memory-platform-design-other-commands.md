---
feature: memory-platform
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Command Index, and the Commands Not Specified Before (Design)

This page is a part of the [memory-platform design](memory-platform-design.md). It lists every `coworker memory` subcommand and the clause that specifies it (DSGN-T), and it specifies the four subcommands that had no clause: `stats` and `metrics` (DSGN-U), `train` (DSGN-V) and `validate` (DSGN-W). Requirements are in the [other-commands PRD part](../prd/memory-platform-prd-other-commands.md). Open questions QUES-Q onward are in the [open questions part](memory-platform-design-open-questions.md).

Everything below was read from the code at commit `aee499f`: `src/coworker/memory/cli_memory.py`, `metrics.py`, `train.py`, `engine.py` and `validate.py`. The code of these four commands did not change between `a0f4ce0`, the commit the entry design was written from, and `aee499f` (`git log a0f4ce0..aee499f` lists no commit for the four modules, and the changes to `cli_memory.py` are in `capture` and `feature-notes`). The score that `metrics` prints is computed by a dashboard module that PRs #27 and #29 did change; whether the printed score changed with them was not checked. They are specified here because a coverage check on 2026-12-12 found them without a clause.

## DSGN-T — Command index

The `memory` command group has 14 subcommands at `aee499f`. Each row names the clause that is the authority for the command.

| Command | What it does | Specified in |
|---|---|---|
| `memory capture` | Turns a finished session's transcript into lessons, candidate skills and graph facts | Entry design DSGN-A; [lesson-quality part](memory-platform-design-lesson-quality.md) DSGN-M to DSGN-O |
| `memory close` | Merges pending graph facts into the graph | Entry design DSGN-B |
| `memory curate` | Ages lessons and exports the active ones | Entry design DSGN-D |
| `memory feature-notes` | Shows or saves the notes picked for a feature | [Feature-notes part](memory-platform-design-feature-notes.md) DSGN-J and DSGN-K |
| `memory init` | Builds the graph from Graphify output | Entry design DSGN-I |
| `memory metrics` | Prints the evolution report | DSGN-U on this page |
| `memory query` | Searches the graph and the vector store together | Entry design DSGN-C |
| `memory refresh` | Writes the memory snapshot and wrong-history rules into `~/CLAUDE.local.md` | Entry design DSGN-E |
| `memory search` | Searches the vector store | Entry design DSGN-C |
| `memory stats` | Prints the size and health of the graph | DSGN-U on this page |
| `memory sync` | Adds new Graphify output to the graph | Entry design DSGN-I |
| `memory train` | Extracts lessons from every past session in the analytics database | DSGN-V on this page |
| `memory validate` | Runs one task twice, without and with memory, and compares | DSGN-W on this page |
| `memory wrong-history` | Records a past mistake or rebuilds the index of them | Entry design DSGN-I |

The memory MCP server (`python -m coworker.memory.mcp_server`) is not a subcommand and still has no clause of its own. What its search tool sends and counts is stated in the [data-flows part](memory-platform-design-data-flows.md), DSGN-R and DSGN-S.

## DSGN-U — `memory stats` and `memory metrics`

Both commands only read and print. Neither changes a file or calls an outside service. They implement PRD-T and PRD-U.

**`coworker memory stats`** takes no option. It loads the knowledge graph. When the graph has no node, it prints "Graph is empty." and exits 0. Otherwise it prints one table:

| Row | Content |
|---|---|
| Schema version | The graph file's schema version |
| Total nodes | The number of nodes, followed by one row per node type with its count |
| Total edges | The number of edges, followed by one row per provenance with a count. These counts are of nodes by provenance, not of edges, although they are printed under the edges row (QUES-Z). |
| Edge health | How many edges are normal, stale and suppressed today, by their effective weight (entry design, DSGN-C) |

A damaged `graph.json` ends the command with a traceback, as for every graph command (entry design, QUES-C).

**`coworker memory metrics`** takes no option. It prints a report with the time it was made, an evolution score out of 100, and a table of seven rates: skill reuse, task first-pass, memory hit, user correction, refusal, unsafe output, and circuit-breaker trips. It always exits 0.

The evolution score is read from the analytics database through the same function the dashboard uses, so the command and the dashboard show the same number. Its inputs are the share of sessions that used a skill and the number of active skills the agent created. Any failure to read the database gives a score of 0, with no message.

The seven rates are read from `~/.coworker/memory/metrics.json`. No command in `src/` writes that file at `aee499f`, so each rate prints as `N/A`. The Trend column always holds a dash (QUES-Y).

## DSGN-V — `memory train`

`coworker memory train [--limit N] [--target-skills 10] [--target-experiences 10] [--skip-existing | --no-skip-existing]` extracts lessons from sessions already recorded in the analytics database. The PRD lists it as experimental. It implements PRD-V.

**Setup.** The command sets up the vector store, the model client and the analytics database. When any of the three fails, it prints "Setup failed" with the reason and exits 0.

**Which sessions.** The command walks every session in the analytics database and stops after `--limit` sessions have been processed. It skips a session in three cases.

| Case | Rule |
|---|---|
| Already trained | With `--skip-existing`, which is the default, a session is skipped when the vector store already holds a lesson that came from it. This lookup counts as a use of the lesson it finds (DSGN-S). |
| No transcript | The database holds no recorded messages for the session |
| Too little content | The recorded messages hold fewer than 500 characters in total |

**Per session.** The command makes one model call with the same instructions capture uses, over the last 50,000 characters of the recorded transcript. When the reply cannot be parsed, it first tries to close the cut-off text. If that fails, it makes a second model call over the first 30,000 characters. If that fails too, the session yields nothing and no error is recorded for it. Each lesson is stored with the session's project from the database, or with the label `walter-worker` when the database has none.

**Differences from capture.** Training does not follow three rules that capture follows since PR #37 and PR #41 (QUES-Q).

| Rule in capture | In training |
|---|---|
| Lessons are stored as written (DSGN-M) | Lessons go through mem0's inference, which rewrites them and sends each lesson's text to DeepSeek |
| A lesson already stored is skipped (DSGN-N) | There is no duplicate check |
| Graph facts go to a pending dump | Graph facts in the reply are ignored |

**Skills.** A candidate skill counts when the model reports at least ten tool calls for it; `COWORKER_SKILL_THRESHOLD` changes the number. The command counts in how many sessions each skill name appeared. Names that appeared in three or more sessions, at most `--target-skills` of them, are staged for approval. Staging goes through the limit of three per 24 hours (entry design, DSGN-F), and the staged skill names `training-pipeline` as its source session.

**Output.** The command writes `~/.coworker/memory/training-report-<UTC date>.md` with the numbers of sessions processed, lessons stored, skills identified and skills staged, the top skills, and up to 20 errors. It prints one line with the sessions and lessons, and the number of errors when there are any. It exits 0 even when sessions failed. The report line "Experiences stored" is always 0, and `--target-experiences` is accepted and has no effect (QUES-AA).

## DSGN-W — `memory validate`

`coworker memory validate [TASK] [--task-file PATH] [--compare-baseline | --no-compare-baseline]` runs one task twice in headless Claude Code sessions and compares the two runs. A headless session is a run of `claude -p`, which executes one prompt and exits. The PRD lists the command as experimental. It implements PRD-W.

**The two runs.** Each run is `claude -p <prompt> --output-format json` in the current folder, with a limit of 600 seconds plus 30 seconds of grace. The command waits 2 seconds between them. The first prompt is the task followed by an instruction not to use cross-session memory. The second prompt is the task followed by an instruction to run `coworker memory search` before starting.

**The report.** The command prints, for each run, the number of tool calls and a count called incorrect assumptions. It also prints the difference in tool calls, the skills and memory searches found in the second run's output, a verdict, and the elapsed time.

| Value | How it is obtained |
|---|---|
| Tool calls | The `tool_calls` field of the session's JSON result. When the field is absent, the number of times the text `"tool":` appears in the output. |
| Incorrect assumptions | How many of seven marker words appear in the output: incorrect, wrong, error, mistake, hallucination, "didn't work", failed. It is a word count, not a judgment. |
| Verdict | `inconclusive` when either run failed, for example when the `claude` command is not installed. Otherwise `improved` when the second run made fewer tool calls, and `no_change` when it did not. |

**Exit status.** The command exits 0 in every case, including an inconclusive verdict. With neither a task nor a task file it prints a message and exits 0. `--compare-baseline` is accepted and has no effect: both runs always happen (QUES-AA).

**Limits of the comparison.** The first run is only told not to use memory. Nothing removes the blocks in `CLAUDE.local.md` or the SessionStart hook's notes from it, so the two runs do not differ in what they are given, only in what they are told (inference from the code; QUES-AA). Whether these two headless sessions fire the SessionEnd hook, and so are themselves captured, was not checked and is UNKNOWN. What each run sends to a model provider is in the [data-flows part](memory-platform-design-data-flows.md), DSGN-R.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-T command index; DSGN-U, DSGN-V and DSGN-W for the four subcommands that had no clause |
