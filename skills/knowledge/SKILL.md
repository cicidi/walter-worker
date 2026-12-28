---
name: knowledge
version: 0.2.3
description: |
  Use when past sessions should be summarized into short notes and knowledge
  cards in the local analytics database: one session, or every session since a
  date. Use when the user asks to summarize sessions, analyze sessions, or
  write down what a session taught.
triggers:
  - knowledge
  - summarize sessions
  - knowledge card
  - analyze sessions
  - what did we learn
when-to-use: >
  Use when the user wants notes on one or more finished sessions, stored next
  to the record of each session.
license: MIT
compatibility: claude-code,opencode
---

# knowledge

Two commands that summarize recorded sessions with a model and store the
result in the database `~/.ww/analytics/analytics.db`.
`ww config get session.storage.path` prints where it is on this machine.

## When to Use

- Writing notes on one finished session
- Catching up on every session since a date

## When NOT to Use

- Searching what earlier sessions taught → use /memory
- Seeing sessions, tokens and tools → use /dashboard

## What is sent, and to whom

Each session is one request of at most 12,000 characters: its messages, the
tool calls with their arguments, and the instruction. Known forms of keys and
passwords are taken out first. The model is Claude Haiku through the `claude`
command; session content goes to a cloud model (DeepSeek or Gemini) only when
the plugin option `cloud_llm` names it.

Tell the user this before a batch, with the number of days it covers.

## One session

```bash
ww knowledge summarize <session_id>
```

## Several sessions

```bash
ww knowledge analyze                      # yesterday, that day only
ww knowledge analyze --since today
ww knowledge analyze --since "7 days ago"
ww knowledge analyze --since 2026-07-01
ww knowledge analyze --since all          # every session without notes
ww knowledge analyze --all                # every session, also those with notes
```

A day is a day of this machine's clock. A session that has notes already is
skipped; `--all` summarizes it again and replaces its notes. A session without
any text or tool call is never sent. A session that fails is named, and the batch
goes on.

## What is stored

- **Notes**, at most one set per session, in the table `session_summaries`:
  `context_to_remember`, `efficiency_tip`, `memory_keywords` and
  `efficiency_score` (a number the model picks; it has no fixed scale).
- **Cards**, when the model's answer holds any, in the table `knowledge`: type,
  title, summary, evidence and project. A card comes from one session and is
  linked to it in `knowledge_sessions`. The same card is not stored twice for
  one session, and the printed number counts only the cards that were stored.

An answer that is empty or cannot be read changes nothing and is reported as a
failure.

To read the notes of a session, with the path that command prints:

```bash
sqlite3 ~/.ww/analytics/analytics.db \
  "SELECT context_to_remember, efficiency_tip FROM session_summaries WHERE session_id = '<session_id>'"
```
