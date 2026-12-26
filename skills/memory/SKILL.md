---
name: memory
version: 0.2.1
description: |
  Use when searching past session memories, knowledge cards, or the code
  knowledge graph. Use when the user asks to search memory, recall past work,
  find related sessions, or query what was learned. Wraps `coworker memory query`.
triggers:
  - search memory
  - memory search
  - recall
  - what did we learn
  - find past session
  - knowledge graph
  - memory query
when-to-use: >
  Use when searching past session summaries for what was learned or decided,
  finding knowledge cards on a topic or feature, querying the code knowledge
  graph, or recalling past work before starting a related task.
license: MIT
compatibility: claude-code,opencode
---

# memory

Search the memory graph and session memories via `coworker memory query`.

## When to Use

- Searching past session summaries for what was learned or decided
- Finding knowledge cards related to a topic or feature
- Querying the code knowledge graph for relevant files or functions
- Recalling past work before starting a related task

## When NOT to Use

- Extracting new memories from sessions → use /knowledge
- Searching git history → use git log directly
- Searching the web → use web search

## Process

### Step 1: If no query given

Form the query from the task at hand: the feature, the file, the error, the
decision in question. A few keywords or a short question works best. Ask the
user only when there is no task to go on.

For notes about one project, this is faster and returns each note in full:

```bash
coworker memory search "<question>" --project <project folder name> --limit 10
```

### Step 2: Run the query

```bash
coworker memory query "<user's question>" --mode both --top-k 30
```

**Mode options:**
- `--mode both` (default) — search both the code graph AND session memories
- `--mode graph` — code structure only (functions, files, modules)
- `--mode vector` — session memories only (summaries, knowledge cards)

**Tuning:**
- `--top-k 20` — fewer results, faster
- `--top-k 50` — more results, for thorough searches
- `--min-score 0.5` — stricter relevance filter
- `--budget 4000` — room for more results; each is cut at 120 characters

### Step 3: Interpret results

The command outputs two tables:
- 🔗 Knowledge Graph — code nodes (functions, files, modules) with
  labels, types, source files, and path weights
- 🧠 Session Memory — memory cards from past sessions with content,
  type, and relevance score

Synthesize what was found and present it clearly to the user. A line that
says a search failed means the question is still open, not that nothing is
known.

### stats — Memory graph overview

When the user asks about memory stats or health:

```bash
coworker memory stats
```

Shows: node count by type, edge count by relation, provenance, and edge
health (normal/stale/suppressed).
