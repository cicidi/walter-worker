# Advocate report: harness loop, batch 4

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch4.md`. No code was changed. Checks ran in a scratch folder with `BACKUP_ROOT` and the managed record pointed away from home. Baseline: `test_backup.py`, `test_opencode_adapter.py`, `test_gemini_adapter.py` — 46 passed.

## 1. Fix 1 (restore `~/.claude.json` by key) — amended

The design is right, and no simpler design is as safe. Close these holes first.

- **Callers.** Only `cli.py:1482` calls `backup.restore`. Uninstall does its own `cp` (`setup/uninstall.sh:253-275`).
  `pristine` holds `.taken`, `settings.json`, `CLAUDE.md`, `absent.txt` (`setup/install.sh:82-95`): no `~/.claude.json`, so uninstall cannot and should not restore it.
- **Other files.** `<project>/.mcp.json` (`claude.py:241`) is the user's file, usually in git; Claude Code does not rewrite it in the background.
  `~/.claude/settings.json` is config, not state. Whole-file restore stays right for both.
- **Hole A (data loss).** The proposal copies the whole snapshot when the live file "does not hold a JSON object".
  `_sync_mcp` treats that case as a read in the middle of a Claude Code write and leaves the file alone (`claude.py:158-171`).
  Change: whole copy only when the live file is missing. When it does not parse, read once more, then skip it with a warning.
- **Hole B (path compare).** `_mirror` resolves symlinks (`backup.py:26`). Compare `orig == (Path.home() / ".claude.json").resolve()`, computed inside `restore()`.
  Checked: `Path.home()` follows a monkeypatched `HOME` at call time, so the fake-HOME tests in `test_cli.py:2434` work.
  Do not import `CLAUDE_GLOBAL_MCP`: it is fixed at import (`claude.py:15`), and `claude.py` already imports `backup`.
- **Hole C.** A snapshot from before #46 may be wanted whole. Print the snapshot file path so the user can copy it by hand. No new flag.
- **Hole D.** The managed record is not restored. The next sync puts today's servers back. A server that sync had retired comes back as "the user's" and is never retired again. Say this in the output.
- **Hole E.** The prompt "Overwrite those paths with the backed-up copies?" (`cli.py:1477`) is false for this file. Reword it.
- **Count.** 14 `json-sync` snapshots hold the file, not 15 (`20261205-134503` holds only `settings.json`).

## 2. Fix 2 (one atomic write in the OpenCode adapter) — amended

- **Bytes.** `json.dump(indent=2)` and `json.dumps(indent=2)` gave equal text, with no trailing newline. Output is ASCII, so the encoding change does not matter.
- **Tests.** No OpenCode test captures stdout. Two assert the `updated` line (`test_opencode_adapter.py:52`, `:255`): keep it unconditional, as `gemini.py:55` does.
  The helper prints a `backup: 1 path(s)` line when an existing file changes. That line is new for OpenCode.
- **Bad config.** A comment in the file gives `JSONDecodeError`; a JSON list gives `AttributeError`. The file is untouched in both, today and after. `cli.py:399-402` catches it per tool.
- **Hole A (order).** With `"permission": "allow"` (a string) today: MCP is written, then `AttributeError`.
  After the fix the crash comes before the write, but `_save_managed_mcp` (`opencode.py:64`) has already recorded the server.
  Change: write first, save the record after, as `claude.py:199-200` does. Guard `permission` with `isinstance(..., dict)`. `gemini.py:52-54` has the same order.
- **Hole B (symlink, mode).** The helper replaced a symlinked config with a plain file and left the link target unchanged. Today's code writes through the link. Mode went 0664 to 0600.
  Change: resolve the path at the top of `_write_json_atomic`, or write this down as accepted.
- **Finding, no rewrite proposed.** This machine has both `config.json` (holds `mcp`, `permission`) and `opencode.json` (`$schema`, `model`, `provider`).
  Strings in the installed binary show the global loader merges `config.json` first, then `opencode.json`; later wins.
  So the global file is read, at the lowest priority: `model` from `opencode.json` beats the one we write.
  The project loader lists only `opencode.json` and `opencode.jsonc`, so `<project>/.opencode/config.json` (`opencode.py:25`) is probably not read. Confidence 75%.

## 3. Fix 3 (retire the last managed server) — amended; one claim refuted

- **Refuted.** "The Claude adapter has no such guard." `_sync_mcp` has none, but its only caller does: `claude.py:266` `if config.mcp:`.
  Claude has the same bug, and it is the main tool. The record on this machine lists 5 servers for each of 4 files, `~/.claude.json` included.
- **Reproduced.** OpenCode and Gemini: sync with `x`, then sync with an empty list. `x` stays in the file and in the record.
- **Simpler rule.** Use `if config.mcp or _load_managed_mcp(path):` in all three adapters and leave the block body as it is. Walk-through:
  - Record has X, list emptied, file has X and U: X removed, U kept, record empty. Right.
  - Record empty, no key, list empty: block skipped, no key, no record write. `test_empty_mcp_list_does_not_write_mcp_key` still passes.
  - Record has X, user edited X: X kept, record empty, X is the user's now. Right.
  - All servers disabled: block runs as today and writes `mcp: {}`. `test_all_servers_disabled_writes_empty_mcp` (`:121-134`) still passes.
  - Record has X, user already deleted X and the key: an empty key is written once. Harmless.
- **Why not the proposed rule.** "Write the key only when non-empty or already present" breaks the all-disabled test above. The simpler rule changes no pinned test.
- **Add.** One test per adapter: sync X, sync empty, X gone, the user's server kept, record empty. Re-run `test_claude_adapter.py:335` (null server list).

## 4. Fix 4 (delete 26 test leftovers) — confirmed, with corrections; needs the user's OK

- **Count.** 26 folders: 5 `json-sync`, 19 `upgrade`, 2 `init`. Every file in them is under `tmp/pytest-of-cicidi/`. None is empty.
- **Wrong date.** Not all are 2026-09-25. The 2 `init` folders are dated 2026-07-07.
- **Smaller gain than stated.** `json-sync` and `upgrade` sit exactly at the cap of 20, and the leftovers are the oldest, so `prune` drops them first (`backup.py:100`).
  5 more sync snapshots and 19 more upgrades clear them with no action. Only the 2 `init` folders would stay.
- **Rule.** Also require at least one file and a name matching `^\d{8}-\d{6}-`. An empty folder passes "every file is under tmp/pytest-of-" for free.
- **Current tests.** The autouse fixture (`tests/python/conftest.py:186-200`) covers `tests/python` only. `tests/analytics` and `tests/memory` have no backup or adapter use.
  `tests/conftest.py:47` runs the installer with a temp `HOME`. No pytest folder is newer than 2026-09-25 10:55. No current leak found.
- **Consent.** This deletes files on the user's machine, outside the repo. Ask first, or skip it.

## 5. Worse problems in the same code

1. **The Claude adapter never retires its last server** (`claude.py:266`). Part of Fix 3. Do it first.
2. **`coworker restore` takes any folder under backups** (`cli.py:1453-1455`). 22 hand-made folders here are not in mirror layout (`pristine`, `pre-fullsync-…`, `reinstall-…`).
   Checked with the copy stubbed: restoring `pristine` targets `/CLAUDE.md`. A normal user gets an uncaught `PermissionError` (`cli.py:1483` catches only `FileNotFoundError`).
   Root gets files written into `/`. Change: refuse a folder whose name does not match `^\d{8}-\d{6}-`. Same function as Fix 1; do them together.
3. **Restore has no undo.** It overwrites without a snapshot (`backup.py:126-133`). Add `snapshot(live targets, "pre-restore")` before the loop.
4. **The managed record is not written atomically** (`claude.py:147`). A broken record reads as empty (`claude.py:111`); every managed server then counts as the user's for good.
5. **Uninstall leaves coworker's MCP servers** in all three tools (`setup/uninstall.sh` never touches them). Later batch; Fix 3 is what makes a clean removal possible.

Suggested order: Fix 3 on three adapters, Fix 1 with item 2, Fix 2, then Fix 4 after asking.
