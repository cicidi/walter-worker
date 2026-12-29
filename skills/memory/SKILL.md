---
name: memory
version: 0.3.0
description: |
  Use when searching past session memories, knowledge cards, or the code
  knowledge graph. Use when the user asks to search memory, recall past work,
  find related sessions, or query what was learned. Wraps `ww memory query`.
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

Search the memory graph, session memories and Claude Code's own memory via `ww memory query`.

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
ww memory search "<question>" --project <project folder name> --limit 10
```

### Step 2: Run the query

```bash
ww memory query "<user's question>" --mode both --top-k 30
```

**Mode options:**
- `--mode both` (default) — search both the code graph AND session memories
- `--mode graph` — code structure only (functions, files, modules)
- `--mode vector` — session memories and Claude's own memory, no code

**Tuning:**
- `--top-k 20` — fewer results, faster
- `--top-k 50` — more results, for thorough searches
- `--min-score 0.5` — stricter relevance filter
- `--budget 4000` — room for more results; each is cut at 120 characters

### Step 3: Interpret results

The command outputs two tables and a list:
- 🔗 Knowledge Graph — code nodes (functions, files, modules) with
  labels, types, source files, and path weights
- 🧠 Session Memory — memory cards from past sessions with content,
  type, and relevance score
- Claude's own memory — notes Claude Code wrote by itself, in any project, found
  by the words of the question. Each names its file: read it for the whole note.
  An English note is not found by a Chinese question; ask in both languages.

Synthesize what was found and present it clearly to the user. A line that
says a search failed means the question is still open, not that nothing is
known.

### stats — Memory graph overview

When the user asks about memory stats or health:

```bash
ww memory stats
```

Shows: node count by type, edge count by relation, provenance, and edge
health (normal/stale/suppressed).
