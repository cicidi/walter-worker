# Research: harness loop, batch 4 (config writes that can lose data)

Date: 2026-12-05. Written before any change, for an adversarial review (global CLAUDE.md section 0.5).
Base: `origin/master` at `c5e29ce`. Pull requests #47 and #48 are open and touch other files.

## Fix 1 — `coworker restore` puts back the whole `~/.claude.json`

**Now.** `adapters/claude.py:_write_json_atomic` snapshots a file before it changes it and
`backup.snapshot` prints `restore: coworker restore <dir>` (`backup.py:56`).
`backup.restore` (`backup.py:109-131`) copies every file in the snapshot over its original path.

**Problem.** `~/.claude.json` is Claude Code's own state file. Claude Code rewrites it about
once a minute (projects, usage counters, onboarding marks). Since #46, sync changes only its
`mcpServers` key. Restoring the whole file from a snapshot throws away everything Claude Code
wrote after the snapshot, to undo a change that touched one key. Before #46 the snapshots
were the only full copies; 15 of the 20 `json-sync` snapshots on this machine hold this file.

**Proposed.** In `backup.restore`, a file whose target is `Path.home() / ".claude.json"` is
restored by key: read the live file, set its `mcpServers` to the snapshot's value (remove
the key if the snapshot has none), write with tmp + rename. When the live file is missing
or does not hold a JSON object, copy the whole snapshot file as today. The CLI lists the
file as `~/.claude.json (mcpServers only)` before asking. Every other path is restored as today.

**Not chosen.** (a) Only change the hint text: the command would still overwrite a week of
state after one "y". (b) Refuse to restore the file: leaves no undo for the sync.

## Fix 2 — the OpenCode adapter writes its config in place, twice

**Now.** `adapters/opencode.py:66-67` and `:76-77`: `open(config_path, "w")` + `json.dump`,
once after the MCP merge and again after adding the `coworker *` permission. No temp file,
no snapshot, and it writes when nothing changed. The Claude and Gemini adapters use
`_write_json_atomic` (snapshot first, tmp + rename, no write when the content is the same).
A crash or a full disk between `open(..., "w")` and the end of `json.dump` leaves an empty
or half-written `~/.config/opencode/config.json`.

**Proposed.** Build the whole document first (extra keys, MCP, permission), then one
`_write_json_atomic(config_path, existing)`. The action line stays `updated <path>`.

## Fix 3 — the last managed MCP server is never retired (OpenCode and Gemini)

**Now.** Both adapters run the MCP block only `if config.mcp:` (`opencode.py:39`,
`gemini.py:33`). When the user empties the `mcp:` list in `coworker.yaml`, the block is
skipped: servers that coworker wrote stay in the tool's config for good, and the
managed-server record still lists them. `_sync_mcp` in the Claude adapter has no such guard.

**Proposed.** Always run the retire step. Write the `mcp` / `mcpServers` key only when the
merged map is not empty or the key was already in the file, so an empty list still adds no
key to a config that had none (pinned by `test_empty_mcp_list_does_not_write_mcp_key`).
Call `_save_managed_mcp` only when there is something to record or something was recorded.

## Fix 4 — test leftovers in the real backup folder (this machine, not the repo)

**Now.** `~/.coworker/backups` holds 26 snapshot folders whose only content is under
`tmp/pytest-of-<user>/...`: 5 labelled `json-sync`, 21 labelled `upgrade` or `init`, all dated
2026-09-25. They were written by test runs before `tests/python/conftest.py:196-200` pointed
`BACKUP_ROOT` at a temp folder. `prune` keeps the newest 20 per label, so each leftover takes
a slot that a real snapshot would have.

**Proposed.** Delete those 26 folders (a folder is deleted only when every file in it is
under `tmp/pytest-of-`). Nothing else in `~/.coworker/backups` is touched; the three large
one-off copies (two `analytics.db` copies, `pre-feature-rename`, 238 MB together) are left
for the user to decide.

## Risks to check

- Fix 1: a snapshot taken before #46 may hold a `mcpServers` map the user has since edited
  by hand; key restore overwrites those edits (whole-file restore did too).
- Fix 1: Claude Code may write between our read and our rename (same race as sync).
- Fix 2: `_write_json_atomic` uses `json.dumps(indent=2)`; the old code used `json.dump(indent=2)`
  — same bytes, minus nothing? Trailing newline and key order to compare.
- Fix 3: tests that pin today's behaviour (`test_all_servers_disabled_writes_empty_mcp`).
- Tests on this branch need `env -u COWORKER_DASHBOARD_PASSWORD` until #47 is merged.

## Outcome (after the adversarial review)

The review is in `2026-12-05-harness-loop-batch4-advocate.md`. What changed in the plan:

- **Fix 3 covers all three adapters.** The claim that the Claude adapter was free of the bug
  was wrong: `_sync_mcp` has no guard, but its caller had (`if config.mcp:`). The rule is
  the reviewer's simpler one, `if config.mcp or _load_managed_mcp(path):`, with the block
  body unchanged; no pinned test changes.
- **Fix 1: a live file that does not parse is left alone**, after one more read. The plan
  said "copy the whole snapshot" for that case, which is the mid-write case sync avoids.
  A whole copy happens only when the file is missing.
- **Fix 1 also guards the folder.** `coworker restore` took any folder under the backup
  root; a hand-made one such as `pristine` holds files at its top level, which were
  "restored" to `/CLAUDE.md`. Only folders named `<date>-<time>-<label>` are accepted now.
- **Restore can be undone.** The files about to be overwritten are copied first to a
  `pre-restore` snapshot (taken without pruning, so it cannot delete the folder being read).
- **Fix 2: the managed-server record is saved after the config file**, and a `permission`
  that is one word (`"allow"`) is left alone instead of crashing.
- **`_write_json_atomic` writes through a symlink and keeps the file's mode.** It used to
  replace a linked config with a plain file and turn 0664 into 0600.
- **Fix 4 is not done.** The 26 folders are test leftovers, but deleting files on the user's
  machine needs the user's word, and pruning removes all but two of them as real snapshots
  arrive.

Verified: 13 new tests fail without the source changes and pass with them. On copies of this
machine's OpenCode and Gemini configs in a throwaway home: a sync with nothing new writes
nothing (same bytes, same mtime); emptying the list removes the five servers coworker wrote
and leaves every other key and the file mode as they were.

Found, not fixed here:
- OpenCode reads `opencode.json` before `config.json` for shared keys, and probably does not
  read `<project>/.opencode/config.json` at all (reviewer: 75% sure, from strings in the binary).
- `_save_managed_mcp` writes its record in place (`adapters/claude.py`, `path.write_text`).
- `coworker uninstall` does not remove the MCP servers coworker wrote.
- A restore of `~/.claude.json` does not restore the managed-server record, so the next
  `coworker sync` writes the list from `coworker.yaml` again; the command now says so.
