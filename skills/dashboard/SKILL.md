---
name: dashboard
version: 0.1.3
description: |
  Use when viewing analytics, starting the web dashboard, importing session
  data, or managing the analytics daemon. Use when the user asks for
  dashboard, analytics, session stats, or data import.
triggers:
  - dashboard
  - analytics
  - session stats
  - import sessions
  - analytics dashboard
  - show dashboard
  - data import
when-to-use: >
  Use when starting the web analytics dashboard, importing session data
  one-shot or continuously, or checking analytics status and managing
  background daemons.
license: MIT
compatibility: claude-code,opencode
---

# dashboard

Manage the analytics dashboard and session data pipeline. DB is auto-created
on first use — no separate init step needed.

## When to Use

- Starting the web analytics dashboard
- Importing session data (one-shot or continuous)
- Checking analytics status or stopping background daemons

## When NOT to Use

- Searching past session content → use /memory
- Extracting knowledge from sessions → use /knowledge
- Git history or code stats → use git commands directly

## Process

### No subcommand given

Ask the user what they want to do. Present the three options:
1. Start the web dashboard
2. Import session data once
3. Start or stop the background import

The headings below name these tasks; they are not options of the command.

### Commands

| Command | Behavior |
|---------|----------|
| `coworker analytics dashboard [--port 8099] [--host 127.0.0.1] [--db PATH]` | Serves the dashboard on http://localhost:8099 until it is stopped |
| `ww dashboard [PAGE]` | Opens the dashboard in the terminal, with the same pages and no server. It needs a terminal of its own, so the user runs it, not you |
| `coworker analytics import` | Imports every session not yet in the database, once |
| `coworker analytics daemon` | Does the same every 30 minutes until it is stopped |

### start

```bash
# Dashboard only
coworker analytics dashboard

# Dashboard + background auto-import daemon
coworker analytics dashboard &
coworker analytics daemon
```

Open http://localhost:8099 in a browser after starting. Pages:

- **Overview** — when you work (weekday × hour), totals, and what stands out.
- **Insights** — where tools fail and why, which capabilities you use, how you
  prompt, session shape, tokens and cache.
- **Memory** — whether capture, storage and recall are paying off, plus a
  browser for stored lessons.
- **Sessions**, **Tools and skills**, **Files**, **Projects** — explorers with
  expandable rows.
- **Rules** — the standing rules in `~/.coworker/rules.yaml`, each with an on/off switch. The rules that are on are written into `CLAUDE.local.md` when a feature is started or activated, and a switch changed on the page is written at once into every project folder and worktree that has an active feature.
- **Evolution** — agent-written skills and drafts awaiting review.
- **Data health** — how much of each field is actually recorded.

One filter bar (agent, model, project, time range) drives every page except
Memory, Rules, Evolution and Data health.

If the dashboard service is installed (`coworker service install`), it
already serves 8099 — check with `coworker service status` and open the URL
instead of starting a second copy, which would fail with "address already in
use". `coworker service restart` restarts it after a change.

### import

```bash
coworker analytics import
```

Imports Claude Code sessions from `~/.claude/projects/` and OpenCode sessions
from `~/.local/share/opencode/opencode.db`. Only imports sessions not already
in analytics.db. Auto-detects the feature name from CLAUDE.local.md or
branch name.

### stop

```bash
pkill -f "coworker analytics daemon"
```
