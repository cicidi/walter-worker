# Advocate report: harness loop, batch 6

Date: 2026-12-05. Reviews `2026-12-05-harness-loop-batch6.md`. Nothing was changed.
Checked against origin/master and, read-only, the record on this machine (paths and names only).

## 1. Uninstall removes the MCP servers coworker recorded — AMENDED

**The stated harm is wrong.** `memory-graph` runs `python3 -m coworker.memory.mcp_server` (`src/coworker/memory/mcp_server.py:6-10`), not a `coworker` command. `uninstall.sh` has no pip or pipx line, so the package stays and the server keeps working. The real reason is "uninstall leaves what sync wrote". Rewrite the reason before building.

**"Recorded" is not "added".** `claude.py:207` lets our entry win on a name clash and `claude.py:210` records every enabled server. A server the user had before coworker, under the same name, is recorded as ours and would be removed. On this machine the record holds `discord, github, memory-graph, slack, telegram` for all four files, all still equal to the record; `actionlayer` is not recorded and would stay. Four of the five are the user's own servers from `coworker.yaml`.
**One question for the user before building:** should uninstall remove those four from Claude, Gemini and OpenCode? `coworker.yaml` is kept, so nothing is lost for good.

**No decision forbids it.** ARD-B (`core-cli-decision-history.md:24`) and `core-cli-design.md:60` cover sync only. The batch-4 advocate (line 73) listed this as a later batch. After the change, `core-cli-design.md:60` needs one sentence. Ask the user whether it needs an ARD.

| Case | Evidence | What to do |
|---|---|---|
| `BACKUP_DIR` unset | `uninstall.sh:71-76` sets it only when `settings.json` exists; `set -u` at line 2 | Create the folder outside the `if`. Otherwise the script dies after the file pass, manifest still there. |
| Backup names collide | `uninstall.sh:74` already writes `$BACKUP_DIR/settings.json`; Gemini's file has the same name; so do several `.mcp.json` | Mirror the full path under `$BACKUP_DIR/mcp/`, as `backup.py` `_mirror` does. |
| Both keys | Claude/Gemini: `command` is a string (`claude.py:190`). OpenCode: `type`, `enabled`, `command` is a list (`opencode.py:46`) | Checking `mcpServers` and `mcp` is safe: the shapes cannot be equal. Pop only from a key that is already an object. Never create a key. |
| File gone | record is pruned only on save (`claude.py:148-151`) | Skip quietly. Count as handled. |
| Symlink | `claude.py:84-85` | Resolve, write to the target. Run the git check on the resolved path. |
| Parse failure | `_restore_claude_state` reads twice (`backup.py:139-140`) | Read once more after a short wait. Then leave the file, keep its key in the record, print the server names to remove by hand. A second uninstall cannot run: line 245 removes the manifest and lines 32-43 then exit 1. Say so. |
| Lost update | Claude Code rewrites `~/.claude.json` about once a minute | Read again just before `os.replace`; if the text changed, redo once. Sync has the same window. |
| Tracked project file | the record can hold 32 paths (`claude.py:129`), also project `.gemini/settings.json`, `.opencode/config.json` | Do not edit a file git tracks (`git ls-files --error-unmatch`). Name it in the output. The one here is untracked. |
| Empty object | the record does not say whether the key existed | Leave `{}`. Valid for all four tools. Never delete the file. |
| `permission.bash["coworker *"]` | added on every sync, not recorded (`opencode.py:71-76`) | Do not remove in this batch: nothing shows who added it. Say in the banner that it stays. Park "record it at sync". |
| `--restore-pristine` | restore touches only `settings.json`, `CLAUDE.md` and `absent.txt` paths (`install.sh:87`, `uninstall.sh:253-272`) | Order does not matter; no shared file. Put the pass before line 245. Add MCP to the warning at lines 60-63. |
| Tokens in the backup | all four record entries have `env` | Folder 700, files 600. The proposal has the file mode only. |

**Inline Python rules.** No backticks (noted at `uninstall.sh:129-130`), no `$`, no double quotes, no backslash before `$`, a backtick, `"` or `\`. Single quotes for every key. Do not paste paths into the source as `'$VAR'`; use `os.environ` and `os.path.expanduser`, and pass `BACKUP_DIR` in the environment. Do not copy `2>/dev/null || true` from lines 106 and 220: a hidden failure makes the banner lie. One `try` per file, and `|| warn` so `set -e` does not stop the script half way. The banner needs real counts: servers removed, files changed, files skipped.

**Bats tests to add.** Equal entries go; the user's server and other keys stay. An edited entry stays. OpenCode `mcp` key. A file that does not parse is byte-identical after. No `settings.json` and the script still ends 0. A symlink is still a symlink. Mode is kept. No record file: the pass is silent.

## 2. `_save_managed_mcp` through a temp file — CONFIRMED, with additions

- Callers: `claude.py:210`, `gemini.py:54`, `opencode.py:84`. No test reads the newline or the mode. Tests redirect the path with an autouse fixture (`tests/python/conftest.py:168-183`); a temp file in the same folder works there.
- Keep the trailing newline. Do not call `_write_json_atomic`: it writes no newline and takes a backup.
- **Mode.** The record is `0664` on this machine and holds `env` values, where tokens live. `mkstemp` gives `0600`. Keep `0600`; do not copy the old mode back. Add a test.
- **Symlink.** Resolve first, as `claude.py:84-85` does, or `os.replace` swaps the link for a file.
- **Same weakness, same change:** `gemini.py:54` saves the record before the file write at line 56. If the write fails, the record has already dropped a retired server, so it stays for ever: the exact failure this part describes. `opencode.py:80-84` has the right order. Move line 54 below 56.
- **Same weakness, same file as part 1:** `uninstall.sh:170` dumps `settings.json` in place. A crash leaves the user's settings empty. Three lines to fix with a temp file and `os.replace`.
- Parked: `gemini.py:24-26` and `opencode.py:31-33` crash on a file that does not parse; `claude.py:362,386,441,462` write `CLAUDE.md` files in place.
- Test: make `os.replace` fail; the old record is intact and no `*.tmp` file is left.

## 3. Lint on tests — AMENDED

On a scratch copy, `ruff check tests --fix` fixes 60 and leaves 12 (ruff 0.15.21). `ruff check src` passes.

- **No unused import is a fixture.** Fixtures live in two `conftest.py` files and are autouse or asked for by name. No fixture name is in the F401 list.
- **The three F811 are not fixtures.** `init_db` is a plain function imported at line 4 and again inside three tests (`test_e2e_setup.py:13,47,96`). The fix drops the inner imports, keeps line 4. Safe.
- **One import must not be deleted:** `tests/memory/test_subagent_memory.py:39`, `import anthropic` inside `try`. It probes for the SDK. Ruff does not auto-fix it. Use `importlib.util.find_spec`.

| Unused variable | What it is | Fix |
|---|---|---|
| `tests/python/test_correction_detector.py:19` | `r = subprocess.run(...)`, never checked. Three tests expect `None`; a crashed hook also gives `None` | **Assert** `r.returncode == 0, r.stderr`. The hook exits 0 today for both kinds of prompt (checked). |
| `tests/python/test_claude_adapter.py:181` | `original_replace`, a leftover. The docstring says the temp file is cleaned up; nothing checks it | Drop the name; **assert** no `will_fail.json.*` is left in `tmp_path`. |
| `tests/python/test_claude_adapter.py:803` | `actions = claude.inject_feature(...)`; the test checks the file | Drop the name. |
| `tests/python/test_gemini_adapter.py:52` | `actions = gm.sync(...)`; the test checks the file | Drop the name. |
| `tests/python/test_claude_adapter.py:664` | `settings`, an unused path | Drop the line. |
| `tests/analytics/test_hooks.py:214` | `sessions = _run_hook(...)`; the test checks the index | Drop the name, keep the call. |

- By hand as well: E402 at `test_cli.py:746-747` (move to the top); E702 at `test_adapter_sync_safety.py:106-107` and `test_cli.py:2276` (split the lines).
- **CI.** Ruff is in no file of the repo: not in `pyproject.toml`, not in the workflow. A bare `ruff check` step in the `test` job fails with "command not found". Pin it: ruff is 0.x and a minor release can change the default rules. Use `ruff==0.15.21`, the version this count was made with.
- **Smaller change: a separate `lint` job** — checkout, `pip install ruff==0.15.21`, `ruff check src tests`. One file, no project install, and a lint failure does not hide the test result. Do not add ruff to the `test` extra.

## 4. Missed, and what to cut

- Missed, all small, all belong here: the wrong harm statement; the backup name collision; the `gemini.py` order; the record mode; `uninstall.sh:170`.
- Cut: removing `permission.bash["coworker *"]`; any edit to a project file that git tracks.
- Split: part 1 is the only risky part and waits for the user's answer. Parts 2 and 3 can merge first.
- Verify part 1 in a temp `HOME` only (bats). Never run `uninstall.sh` against the real home.
