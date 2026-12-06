# Research: harness loop, batch 5 (memory is written every session and never read)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).

## What the owner asked for (their past messages, from `analytics.db`)

- 2026-06-12: when a session closes, an LLM summarises it: what was done, lessons, mistakes,
  memory that can be reused.
- 2026-07-28: two memories, a graph and a vector store; "每次 ai 用 context 两边都搜索"
  (each time the AI needs context it searches both).
- 2026-12-05 (the loop request): the harness exists so that Claude knows the project
  "without being given a pile of context each time".

## What happens now (this machine)

- **Write side works.** `on-session-end.sh` runs `coworker memory capture` and
  `coworker memory close`. `~/.coworker/memory/audit.log` holds 401 session-end captures
  since 2026-07-26, the latest today. The graph has 5267 nodes and 6771 edges
  (`coworker memory stats`).
- **Read side is not connected.**
  - `graph_queries` in `analytics.db`: 0 rows before today. The `memory-graph` MCP server:
    0 calls in the 12 days of transcripts that /doctor scanned.
  - The designed read path is `coworker memory refresh` (memory-platform design, DSGN-E):
    it writes up to ten memories of the current project into `~/CLAUDE.local.md`. Nothing
    runs it: no hook, no cron (`grep -rn "memory refresh" src setup` finds the command, a
    dashboard button and one help line). The block in `~/CLAUDE.local.md` was last written
    2026-08-02 and reads "No stored memories yet" under the name `walter-worker`.
  - That design also has one block in one home-level file, so a session in project A would
    read the block last written for project B.
  - No instruction anywhere tells the agent that the memory exists: not the global
    CLAUDE.md template, not the session-start hook. The `memory` skill does (`skills/memory`),
    and had 0 uses.
- **The query itself works.** `coworker memory query "<project terms>"` returned 6 graph
  results and 22 session memories about the right project in 2.2 s wall time (about 20 s
  of CPU across cores, to load the embedding model).

## Proposed (small)

`on-session-start.sh` already tells the agent where the last session stopped. Add one
sentence when `~/.coworker/memory/graph.json` exists:

> Earlier sessions left notes in the memory graph. Before asking the user for background on
> this project, and when an earlier decision or fix would help, run
> coworker memory query "<question>" (about 2 seconds).

No query runs in the hook, so session start is no slower.

## Not proposed here (the owner's decision)

- Running a query in the hook and putting the top results into the context of every session:
  2 s and some hundred tokens per session, relevance unproven.
- Calling `coworker memory refresh` from the hook: it writes the home-level file with the
  cross-project problem above.
- `coworker knowledge analyze` on a schedule (`session_summaries` has 28 rows, all from July):
  one paid LLM call per session, about 420 sessions behind.

## Risks to check

- The script is a single-quoted shell string: no single quote may appear in the new text.
- `tests/hooks/on-session-start.bats` pins the output; other tests may count sentences.
- A machine without the memory feature must not get the sentence.
- Does `coworker memory query` fail loudly or hang when the vector store is down
  (`~/.coworker/memory/qdrant-server`)? The sentence would then send the agent to a broken command.
- The installed hook is a copy in `~/.coworker/analytics/hooks/`; how does it get updated.

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch5-advocate.md`. What changed:

- **The evidence was partly wrong.** Nothing writes `graph_queries`, so its 0 rows prove
  nothing. The reviewer counted recall calls in `tool_calls`: 55 calls in 9 of 264 sessions,
  about 3%, the last on 2026-11-26. "Never read" becomes "read in about 3% of sessions".
- **A different command.** `coworker memory query` has no project filter, cuts each note
  to 120 characters, and exits 0 with unrelated results when the vector store or the key is
  missing. The sentence names `coworker memory search "<question>" --project <folder> --limit 10`
  instead: tried on this machine, 1.3 s, notes of the right project only, in full, and
  "No matching memories found." for an unknown project.
- **A sharper trigger and a failure rule.** The sentence says when to search (before asking
  the user for background; before working out again what an earlier session decided or
  fixed) and that an error is to be reported, not read as "no notes".
- **The condition** is `~/.coworker/memory/audit.log` (capture has run on this machine), not
  the graph file: the search reads the vector store, not the graph.
- **The `memory` skill** told the agent to ask the user what to search for, which stops an
  agent from searching on its own. Step 1 now forms the query from the task. Version 0.2.0.
- **Two new bats cases**: notes captured, and a machine that never captured any.

How to tell whether it works: count sessions with a `coworker memory` call in `tool_calls`
after about 20 new sessions. If the share stays near 3%, a pointer is not enough; the next
step is the owner's choice between putting search results into the context at session
start and dropping the sentence.

Known side effect: each search hit gets `use_count + 1` and a new `last_used`
(`memory/mem0_client.py`), which the curator's 30-day stale rule reads. Searching keeps a
note alive; that is the intended meaning of "used".

Not touched: the stale block in `~/CLAUDE.local.md` (HTML comments, not shown to the model);
`coworker memory refresh` (outside walter-worker it would replace the live wrong-history
rules, memory-platform QUES-F); the 120-character cut in `memory query`.
