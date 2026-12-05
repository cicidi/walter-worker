# Research: `coworker sync` wipes `~/.claude.json`

Date: 2026-12-05. Written before the fix, for an adversarial review (global CLAUDE.md section 0.5).

## What exists now

- `~/.claude.json` is Claude Code's own state file. Besides `mcpServers` it holds
  per-project state (`projects`), usage counters (`skillUsage`, `pluginUsage`),
  `installMethod`, tips history and caches.
- `src/coworker/adapters/claude.py`, `_sync_mcp()` (lines 150-200 at `c2dad71`):
  - line 161 reads only the `mcpServers` key of the existing file;
  - lines 187-188 write back `{"mcpServers": merged}` and nothing else.
- `sync()` passes `CLAUDE_GLOBAL_MCP = ~/.claude.json` when it runs without a
  project directory (line 234). `setup/install.sh:751` runs `coworker sync` at the
  end of every install, and the `walter-worker-upgrade` skill runs the installer.
- The line was introduced in `68d4109` (2026-07-07, "settings ownership — permissions
  union, MCP location, atomic writes"). Source: `git log -S'"mcpServers": merged'`.

## Evidence that the file is wiped

`_write_json_atomic()` snapshots the file before each write, so
`~/.coworker/backups/*-json-sync/` holds the file as it was just before each sync.
Key counts of `.claude.json` in those snapshots (source: `jq 'keys|length'` on each):

| Snapshot (before a sync) | Top-level keys | Projects |
|---|---:|---:|
| 20260925-105306 | 1 | 0 |
| 20261124-190754 | 13 | 0 |
| 20261124-190817 (23 s later) | 2 | 0 |
| 20261127-012451 | 69 | 7 |
| 20261205-120812 | 70 | 9 |
| 20261205-131632 | 29 | 1 |

Claude Code's own backups in `~/.claude/backups/` show the same event from the
other side: 29 keys at 13:15:52, 3 keys (`cachedExtraUsageDisabledReason`,
`mcpServers`, `userID`) at 13:16:55. A session in `~/project/walter-worker` ran
`coworker sync` at 13:16 (its `docs/state/todo.md` says so).

Effect seen by the user: `/doctor` on 2026-12-05 found `skillUsage` holding one
entry and `numStartups` missing after months of use, so it could not tell used
skills from unused ones. Each wipe also drops per-project trust and MCP approvals.

## Proposed fix

1. `_sync_mcp()` loads the whole document, changes only its `mcpServers` key, and
   writes the whole document back.
2. When the merged `mcpServers` equals what the file already holds, do not write.
   Reason: text comparison in `_write_json_atomic()` will almost never match a file
   Claude Code formats itself, so without this every sync would rewrite and
   snapshot a 200 KB file, and widen the window in point 2 of the risks.
3. Tests in `tests/python/test_claude_adapter.py`: other top-level keys survive a
   sync; an unchanged server list leaves the file bytes untouched.
4. After the fix is on master (the CLI is an editable install of the main
   checkout): restore the keys lost today from snapshot `20261205-120812` — add only
   keys that are missing now, never overwrite a key Claude Code has rewritten since.

Not changed: the existing behaviour for a file that is not valid JSON
(`test_sync_mcp_json_decode_error` expects it to be replaced; the snapshot keeps
the broken copy).

## Risks and trade-offs

1. A file that is valid JSON but not an object (a list) — today it raises
   `AttributeError`. The fix treats it like an unreadable file. Inference: this
   never happens with Claude Code's file.
2. Lost update: Claude Code can write the file between coworker's read and its
   replace; that write is lost. The window exists today too. Point 2 of the fix
   removes the write in the common case.
3. `json.dumps` escapes non-ASCII text (`ensure_ascii`), so the file's bytes change
   on a real write although its content does not. Claude Code parses both.
4. Restoring from the snapshot puts back caches that are 90 minutes old. They carry
   their own timestamps and are refreshed by Claude Code.
5. 18 Claude Code sessions are open on this machine. Inference, not verified: each
   re-reads the file before it writes, so a restored key is kept.

## Open questions

- UNKNOWN: whether Claude Code holds a lock file while writing `~/.claude.json`,
  and whether coworker should take it. Not needed for this fix.

## Outcome (after the adversarial review)

The review is in `2026-12-05-sync-wipes-claude-json-advocate.md`. What changed in the plan:

- A file that exists but does not hold a JSON object is now left untouched and a
  `[warn]` action is returned (review finding 2). The old "replace it" test is rewritten.
- The unchanged-check compares against a copy taken before the prune loop, and only
  the file write is skipped; the managed-MCP store is still saved (finding 3).
- `mcpServers: null` is treated as empty.
- The restore uses an allow-list of keys, merges `projects`, `skillUsage` and
  `pluginUsage` per entry, and leaves out account, device and cache keys (findings 5-7).
- Correction to "Effect seen by the user": the snapshots show no MCP approvals; what
  each wipe dropped per project is the folder-trust flag and session statistics.

Verified: `tests/python/test_claude_adapter.py` and `test_adapter_sync_safety.py`,
78 pass; the whole suite, 1234 pass with `COWORKER_DASHBOARD_PASSWORD` unset (with it
set, 49 dashboard tests get 401 before and after this change — a separate problem).
